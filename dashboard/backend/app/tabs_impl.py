"""期貨／類股熱力圖／美股熱力圖／盤中雷達（routers/market.py 呼叫）。

原則同 stock_impl：每支都走 cached()，上游失敗回空資料＋sources 說明，不丟 500。
"""
from __future__ import annotations

import asyncio
import datetime as dt
import math
import re
from typing import Any

from .stock_impl import TZ, cached, _get, _num, sql, _st
from .sources import yahoo, twse

OPENAPI_TAIFEX = "https://openapi.taifex.com.tw/v1"
TAIFEX_INSTI_API = f"{OPENAPI_TAIFEX}/MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate"
TX, MTX, TMF = "臺股期貨", "小型臺指期貨", "微型臺指期貨"
WHO = {"外資及陸資": "foreign", "投信": "trust", "自營商": "dealer"}


def _now() -> dt.datetime:
    return dt.datetime.now(TZ)


def _iso8(s: str) -> str:
    s = (s or "").replace("/", "").replace("-", "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else s


def _i(x) -> int:
    v = _num(x)
    return int(v) if v is not None else 0


# ================================================================ 期貨
def _insti_rows_from_openapi(rows: list[dict]) -> list[dict]:
    """OpenAPI 列 → 統一格式 {date, contract, who, trade_long, ...}"""
    out = []
    for r in rows:
        who = WHO.get(r.get("Item", ""))
        date = _iso8(r.get("Date", ""))
        # 日期或淨額欄位缺漏（例如來源改欄名）就丟掉該列，不能讓缺值變成 0
        if (not who or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)
                or _num(r.get("TradingVolume(Net)")) is None or _num(r.get("OpenInterest(Net)")) is None):
            continue
        out.append({"date": date, "contract": r.get("ContractCode", ""), "who": who,
                    "trade_long": _i(r.get("TradingVolume(Long)")), "trade_short": _i(r.get("TradingVolume(Short)")),
                    "trade_net": _i(r.get("TradingVolume(Net)")), "oi_long": _i(r.get("OpenInterest(Long)")),
                    "oi_short": _i(r.get("OpenInterest(Short)")), "oi_net": _i(r.get("OpenInterest(Net)"))})
    return out


async def insti_latest(force: bool = False) -> list[dict]:
    """期交所 OpenAPI 三大法人期貨（全部商品，只有最新一個交易日）→ 統一格式；抓取失敗回 []。"""
    async def f():
        return (await _get(TAIFEX_INSTI_API)).json()
    return _insti_rows_from_openapi(await cached("fut:oa_insti", 1800, f, force) or [])


def insti_complete(rows: list[dict]) -> bool:
    """台指期三種身份別都有才算完整，避免把缺漏的身份別當成 0。"""
    return {r["who"] for r in rows if r["contract"] == TX} == set(WHO.values())


async def insti_by_date(date: str) -> list[dict] | None:
    """盤後逐日累積的 dashboard/futures_insti/<date>.json（OpenAPI 沒有歷史，只能查累積過的日子）。"""
    from starlette.concurrency import run_in_threadpool
    pre = getattr(_st(), "precomputed", None)
    if not pre or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return None
    return (await run_in_threadpool(pre, f"futures_insti/{date}") or {}).get("rows")


def _fut_quote(rows: list[dict], session: str) -> dict | None:
    cands = [r for r in rows if r.get("Contract") == "TX" and r.get("TradingSession") == session
             and str(r.get("ContractMonth(Week)", "")).isdigit() and len(r["ContractMonth(Week)"]) == 6
             and _num(r.get("Last")) is not None]
    if not cands:
        return None
    r = min(cands, key=lambda x: x["ContractMonth(Week)"])
    pct = r.get("%") or ""
    if pct and not pct.startswith(("-", "+")):
        pct = "+" + pct
    oi = _num(r.get("OpenInterest"))
    return {"date": _iso8(r.get("Date", "")), "time": "13:45" if session == "一般" else "05:00",
            "month": r["ContractMonth(Week)"], "open": _num(r.get("Open")), "high": _num(r.get("High")),
            "low": _num(r.get("Low")), "last": _num(r.get("Last")), "change": _num(r.get("Change")),
            "change_pct": pct, "volume": _i(r.get("Volume")), "open_interest": int(oi) if oi is not None else 0}


def _eq(tx, mtx, tmf) -> float:
    """折合大台口數：小台 1/4、微台 1/20。"""
    return round(tx + mtx / 4 + tmf / 20, 2)


def build_futures(insti: list[dict], quotes: list[dict], pcr: list[dict], date: str) -> dict:
    by = {(r["contract"], r["who"]): r for r in insti}
    keys = ("trade_long", "trade_short", "trade_net", "oi_long", "oi_short", "oi_net")
    out: dict[str, Any] = {}
    if any(c == TX for c, _ in by):
        out["insti"] = {"available": True, "date": date,
                        **{w: {k: by.get((TX, w), {}).get(k, 0) for k in keys} for w in WHO.values()}}
    else:
        out["insti"] = {"available": False, "date": date}
    day, night = _fut_quote(quotes, "一般"), _fut_quote(quotes, "盤後")
    out["quotes"] = {"available": bool(day or night), "month": (day or night or {}).get("month"),
                     "date": (day or night or {}).get("date"), "day": day, "night": night}
    p = next((x for x in pcr if _iso8(x.get("Date", "")) == date), pcr[0] if pcr else None)
    out["pcr"] = ({"available": True, "date": _iso8(p["Date"]), "oi_ratio": _num(p.get("PutCallOIRatio%")),
                   "vol_ratio": _num(p.get("PutCallVolumeRatio%")), "put_oi": _i(p.get("PutOI")),
                   "call_oi": _i(p.get("CallOI"))} if p else {"available": False})
    mtx_oi = sum(_i(r.get("OpenInterest")) for r in quotes if r.get("Contract") == "MTX"
                 and r.get("TradingSession") == "一般" and str(r.get("ContractMonth(Week)", "")).replace("W", "").isdigit())
    if (MTX, "foreign") in by and mtx_oi:
        inst = sum(by.get((MTX, w), {}).get("oi_net", 0) for w in WHO.values())
        out["mtx_retail"] = {"available": True, "date": date, "total_oi": mtx_oi, "retail_net": -inst,
                             "ratio_pct": round(-inst / mtx_oi * 100, 2)}
    else:
        out["mtx_retail"] = {"available": False}
    if (TX, "foreign") in by:
        def blk(field):
            res, tot = {}, {"tx": 0, "mtx": 0, "tmf": 0}
            for w in WHO.values():
                v = {k: by.get((c, w), {}).get(field, 0) for k, c in (("tx", TX), ("mtx", MTX), ("tmf", TMF))}
                v["eq"] = _eq(v["tx"], v["mtx"], v["tmf"])
                res[w] = v
                for k in tot:
                    tot[k] += v[k]
            tot["eq"] = _eq(tot["tx"], tot["mtx"], tot["tmf"])
            res["total"] = tot
            return res
        out["all_session"] = {"available": True, "trade_date": date, "trade": blk("trade_net"),
                              "oi_date": date, "oi": blk("oi_net")}
    else:
        out["all_session"] = {"available": False}
    return out


async def futures(date: str = "", force: bool = False) -> dict:
    srcs: dict[str, str] = {}

    async def oa(name):
        return (await _get(f"{OPENAPI_TAIFEX}/{name}")).json()

    insti = await insti_latest(force)
    quotes = await cached("fut:oa_daily", 1800, lambda: oa("DailyMarketReportFut"), force) or []
    pcr = await cached("fut:oa_pcr", 1800, lambda: oa("PutCallRatio"), force) or []
    d = insti[0]["date"] if insti else ""
    srcs["insti"] = "期交所 OpenAPI 三大法人期貨" if insti else "期交所 OpenAPI 抓取失敗"
    if date and date != d:
        rows = await insti_by_date(date)
        insti, d = rows or [], date
        srcs["insti"] = f"期交所 OpenAPI 每日累積 {date}" if rows else f"{date} 沒有累積資料（期交所 OpenAPI 僅提供最新一日）"
        quotes = [q for q in quotes if _iso8(q.get("Date", "")) == date]
    srcs["quotes"] = "期交所 OpenAPI DailyMarketReportFut（近月台指期）" if quotes else "無行情（OpenAPI 僅提供最新一日）"
    srcs["pcr"] = "期交所 OpenAPI PutCallRatio" if pcr else "抓取失敗"
    out = build_futures(insti, quotes, pcr, d)
    out["sources"] = srcs
    return out


async def taiex_closes(rng: str = "1y") -> dict[str, float]:
    """加權指數收盤（Yahoo ^TWII），{YYYY-MM-DD: close}。"""
    p = await yahoo.chart("^TWII", "1d", rng)
    res = p["chart"]["result"][0]
    ts, cl = res.get("timestamp") or [], res["indicators"]["quote"][0].get("close") or []
    return {dt.datetime.fromtimestamp(t, TZ).strftime("%Y-%m-%d"): round(c, 2) for t, c in zip(ts, cl) if c is not None}


def hist_rows(insti: list[dict], closes: dict[str, float]) -> list[dict]:
    days: dict[str, dict] = {}
    for r in insti:
        if r["contract"] != TX:
            continue
        x = days.setdefault(r["date"], {"date": r["date"]})
        x[f"{r['who']}_oi"] = r["oi_net"]
        x[f"{r['who']}_trade"] = r["trade_net"]
    out = []
    for k in sorted(days):
        x = days[k]
        out.append({"date": k, **{f"{w}_{t}": x.get(f"{w}_{t}", 0) for w in WHO.values() for t in ("oi", "trade")},
                    "close": closes.get(k)})
    return out


async def futures_history(days: int = 60) -> dict:
    from starlette.concurrency import run_in_threadpool
    pre = getattr(_st(), "precomputed", None)
    data = await run_in_threadpool(pre, "market_futures") if pre else None
    if data and data.get("days"):
        rows, src = data["days"], f"盤後彙整 {data.get('updated', '')}".strip()
    else:
        rows = hist_rows(await insti_latest(), {})
        src = "期交所 OpenAPI 最新一日（盤後彙整檔不存在）" if rows else "期交所抓取失敗"
    rows = rows[-max(1, days):] if days > 0 else rows
    return {"count": len(rows), "days": rows, "sources": {"history": src}}


# ================================================================ 類股（官方產業別）
TWSE_INDUSTRY = {
    "01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜",
    "08": "玻璃陶瓷", "09": "造紙工業", "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造業",
    "15": "航運業", "16": "觀光餐旅", "17": "金融保險業", "18": "貿易百貨業", "19": "綜合", "20": "其他業",
    "21": "化學工業", "22": "生技醫療業", "23": "油電燃氣業", "24": "半導體業", "25": "電腦及週邊設備業",
    "26": "光電業", "27": "通信網路業", "28": "電子零組件業", "29": "電子通路業", "30": "資訊服務業",
    "31": "其他電子業", "32": "文化創意業", "33": "農業科技業", "34": "電子商務", "35": "綠能環保",
    "36": "數位雲端", "37": "運動休閒", "38": "居家生活", "91": "存託憑證",
}
_CANON = {v.rstrip("業"): v for v in TWSE_INDUSTRY.values()}


def _canon(name: str) -> str:
    n = (name or "").strip()
    return _CANON.get(n.rstrip("業"), n)


async def industry_map() -> tuple[dict[str, str], list[str]]:
    """代號→產業名稱。上市：TWSE t187ap03_L（產業別代碼，自建對照）；上櫃：TPEx mopsfin_t187ap05_O（產業別名稱）。"""
    errs = []

    async def L():
        d = (await _get("https://openapi.twse.com.tw/v1/opendata/t187ap03_L")).json()
        return {r["公司代號"].strip(): TWSE_INDUSTRY.get(r.get("產業別", "").strip(), "其他業") for r in d}

    async def O():
        d = (await _get("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O")).json()
        return {r["公司代號"].strip(): _canon(r.get("產業別", "")) for r in d if r.get("產業別")}

    a = await cached("ind:L", 86400, L)
    b = await cached("ind:O", 86400, O)
    if a is None:
        errs.append("TWSE t187ap03_L 失敗")
    if b is None:
        errs.append("TPEx t187ap05_O 失敗")
    return {**(b or {}), **(a or {})}, errs


def _tick(p: float) -> float:
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5


def limit_prices(prev: float) -> tuple[float, float]:
    up, dn = prev * 1.1, prev * 0.9
    tu = _tick(up)
    up = math.floor(round(up / tu, 6)) * tu
    td = _tick(dn)
    dn = math.ceil(round(dn / td, 6)) * td
    return round(up, 2), round(dn, 2)


async def last_two_days() -> list[dict]:
    rows = await sql("""WITH d AS (SELECT DISTINCT date FROM price WHERE market='TWSE' ORDER BY date DESC LIMIT 2)
        SELECT strftime(CAST(p.date AS DATE), '%Y-%m-%d') AS date, p.market, p.code, p.name, p.close, p.volume
        FROM price p JOIN d ON p.date=d.date WHERE p.close IS NOT NULL""")
    return rows


async def _sector_data(force: bool = False) -> dict:
    async def build():
        rows = await last_two_days()
        if not rows:
            return {"date": None, "sectors": [], "err": "price 無資料"}
        dates = sorted({r["date"] for r in rows})
        cur, prev_d = dates[-1], (dates[-2] if len(dates) > 1 else None)
        prev = {r["code"]: r["close"] for r in rows if r["date"] == prev_d}
        imap, errs = await industry_map()
        groups: dict[str, list] = {}
        for r in rows:
            if r["date"] != cur or r["code"] not in imap or r["code"] not in prev:
                continue
            pv, c = float(prev[r["code"]]), float(r["close"])
            up, dn = limit_prices(pv)
            groups.setdefault(imap[r["code"]], []).append({
                "code": r["code"], "name": r["name"], "market": "TPEX" if r["market"] == "TPEx" else r["market"],
                "close": c, "prev": pv, "change": round(c - pv, 2), "pct": round((c - pv) / pv * 100, 2) if pv else 0.0,
                "turnover_b": round(c * float(r["volume"] or 0) / 1e8, 2), "limit_up": up, "limit_down": dn})
        sectors = []
        for name, st in groups.items():
            st.sort(key=lambda x: -x["turnover_b"])
            tv = sum(x["turnover_b"] for x in st)
            pct = sum(x["pct"] * x["turnover_b"] for x in st) / tv if tv else sum(x["pct"] for x in st) / len(st)
            sectors.append({"name": name, "pct": round(pct, 2), "turnover_b": round(tv, 1), "count": len(st), "stocks": st})
        sectors.sort(key=lambda x: -x["turnover_b"])
        return {"date": cur, "sectors": sectors, "err": "; ".join(errs)}
    return await cached("sectors:v1", 1800, build, force) or {"date": None, "sectors": [], "err": "建置失敗"}


async def subsectors(force: bool = False) -> dict:
    d = await _sector_data(force)
    src = "recent.parquet 最近兩日收盤；產業別：TWSE t187ap03_L＋TPEx t187ap05_O（官方產業別，無次產業）"
    return {"date": d["date"], "count": len(d["sectors"]), "live_time": "", "sectors": d["sectors"],
            "sources": {"subsectors": src + (f"；{d['err']}" if d.get("err") else "")}}


async def sector_stocks(name: str) -> dict:
    d = await _sector_data()
    s = next((x for x in d["sectors"] if x["name"] == name or x["name"].rstrip("業") == name.rstrip("業")), None)
    stocks = s["stocks"] if s else []
    return {"name": name, "date": d["date"], "count": len(stocks), "pct": s["pct"] if s else None,
            "turnover_b": s["turnover_b"] if s else None, "stocks": stocks, "stale": False,
            "limit_up_count": sum(1 for x in stocks if x["close"] >= x["limit_up"]),
            "limit_down_count": sum(1 for x in stocks if x["close"] <= x["limit_down"]),
            "sources": {"sector": "recent.parquet＋官方產業別" if s else f"找不到產業「{name}」"}}


# ================================================================ 美股熱力圖
US_GROUPS = [('半導體（費半 SOX）', [('NVDA', '輝達', 3400), ('TSM', '台積電ADR', 1050), ('AVGO', '博通', 950), ('ASML', '艾司摩爾', 320), ('AMD', '超微', 240), ('QCOM', '高通', 190), ('TXN', '德儀', 180), ('ARM', '安謀', 160), ('AMAT', '應材', 155), ('MU', '美光', 145), ('LRCX', '科林研發', 125), ('KLAC', '科磊', 115), ('ADI', '亞德諾', 110), ('INTC', '英特爾', 105), ('MRVL', '邁威爾', 85)]), ('科技巨頭（那指核心）', [('AAPL', '蘋果', 3500), ('MSFT', '微軟', 3200), ('GOOGL', 'Alphabet', 2300), ('AMZN', '亞馬遜', 2200), ('META', 'Meta', 1600), ('TSLA', '特斯拉', 1100), ('COST', '好市多', 420), ('NFLX', '網飛', 400)]), ('AI 巨頭 ＆ 算力／航太', [('SPCX', 'SpaceX', 900), ('ORCL', '甲骨文', 500), ('ANT', 'Anthropic', 450), ('PLTR', 'Palantir', 280), ('APP', 'AppLovin', 220), ('ANET', 'Arista網通', 200), ('VRT', 'Vertiv散熱', 140), ('PANW', 'Palo Alto', 125), ('CRWV', 'CoreWeave', 110), ('CRWD', 'CrowdStrike', 110), ('NBIS', 'Nebius算力', 95), ('SMCI', '美超微', 75)])]


async def us_heatmap(force: bool = False) -> dict:
    async def one(sym):
        try:
            p = await yahoo.chart(sym, "1d", "5d")
            res = p["chart"]["result"][0]
            m = res["meta"]
            cl = [c for c in res["indicators"]["quote"][0].get("close") or [] if c is not None]
            price = m.get("regularMarketPrice")
            prev = cl[-2] if len(cl) >= 2 else (m.get("chartPreviousClose") or m.get("previousClose"))
            t = m.get("regularMarketTime")
            return {"available": price is not None and bool(prev), "price": round(price, 2) if price else None,
                    "prev": round(prev, 2) if prev else None,
                    "change": round(price - prev, 2) if price and prev else None,
                    "pct": round((price - prev) / prev * 100, 2) if price and prev else None,
                    "time": dt.datetime.fromtimestamp(t, TZ).strftime("%m/%d %H:%M") if t else ""}
        except Exception as e:
            print(f"[tabs_impl] yahoo {sym} 失敗: {e!r}")
            return {"available": False, "price": None, "prev": None, "change": None, "pct": None, "time": ""}

    async def build():
        sem = asyncio.Semaphore(8)

        async def lim(s):
            async with sem:
                return await one(s)
        syms = [s for _, st in US_GROUPS for s, _, _ in st]
        res = dict(zip(syms, await asyncio.gather(*(lim(s) for s in syms))))
        if not any(v["available"] for v in res.values()):
            raise RuntimeError("Yahoo 全部失敗")
        groups = []
        for gname, st in US_GROUPS:
            stocks = [{"symbol": s, "name": n, **{k: v for k, v in res[s].items() if k != "time"}, "weight": w,
                       "time": res[s]["time"]} for s, n, w in st]
            ok = [x for x in stocks if x["available"]]
            tw = sum(x["weight"] for x in ok)
            groups.append({"name": gname, "avg_pct": round(sum(x["pct"] * x["weight"] for x in ok) / tw, 2) if tw else None,
                           "stocks": stocks})
        times = sorted(v["time"] for v in res.values() if v["time"])
        return {"time": times[-1] if times else "", "groups": groups,
                "sources": {"us": "Yahoo Finance chart（權重、中文名沿用原站）"}}
    out = await cached("usheat:v1", 300, build, force)
    return out or {"time": "", "groups": [], "sources": {"us": "Yahoo Finance 抓取失敗"}}


# ================================================================ 盤中雷達
def is_intraday(now: dt.datetime | None = None) -> bool:
    n = now or _now()
    return n.weekday() < 5 and dt.time(9, 0) <= n.time() <= dt.time(13, 35)


async def _universe(n: int = 600) -> list[dict]:
    return await sql("""WITH d AS (SELECT DISTINCT date FROM price WHERE market='TWSE' ORDER BY date DESC LIMIT 5),
        v AS (SELECT p.code, avg(p.volume) AS avg5 FROM price p JOIN d ON p.date=d.date GROUP BY p.code),
        l AS (SELECT p.code, p.name, p.market, p.volume FROM price p WHERE p.date=(SELECT max(date) FROM d))
        SELECT l.code, l.name, l.market, l.volume, v.avg5 FROM l JOIN v USING(code)
        ORDER BY l.volume DESC NULLS LAST LIMIT ?""", [n])


async def _radar_items_from_parquet() -> list[dict]:
    rows = await sql("""WITH d AS (SELECT DISTINCT date FROM price WHERE market='TWSE' ORDER BY date DESC LIMIT 6),
        x AS (SELECT p.code, p.name, p.market, p.date, p.close, p.high, p.volume,
                     lag(p.close) OVER (PARTITION BY p.code ORDER BY p.date) AS prev,
                     avg(p.volume) OVER (PARTITION BY p.code ORDER BY p.date ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING) AS avg5
              FROM price p JOIN d ON p.date=d.date)
        SELECT * FROM x WHERE date=(SELECT max(date) FROM d) AND prev IS NOT NULL AND close IS NOT NULL
        ORDER BY volume DESC NULLS LAST LIMIT 600""")
    out = []
    for r in rows:
        prev, z, hi = float(r["prev"]), float(r["close"]), float(r["high"] or r["close"])
        up, dn = limit_prices(prev)
        lots = int((r["volume"] or 0) / 1000)
        avg5 = float(r["avg5"] or 0) / 1000
        out.append({"code": r["code"], "name": r["name"], "market": "TPEX" if r["market"] == "TPEx" else r["market"],
                    "price": z, "prev": prev, "change": round(z - prev, 2), "pct": round((z - prev) / prev * 100, 2),
                    "vol_lots": lots, "turnover_b": round(z * lots * 1000 / 1e8, 2),
                    "limit_up": z >= up, "limit_down": z <= dn, "touched_limit_up": hi >= up and z < up,
                    "vol_ratio": round(lots / avg5, 1) if avg5 else None})
    return out


async def _radar_build() -> dict:
    uni = await _universe()
    if not uni:
        raise RuntimeError("price 無資料，無法取代號清單")
    info = {u["code"]: u for u in uni}
    chs = [f"{'otc' if u['market'] == 'TPEx' else 'tse'}_{u['code']}.tw" for u in uni]
    sem = asyncio.Semaphore(3)
    errs = []

    async def batch(b):
        async with sem:
            try:
                return (await twse.mis_quotes(b)).get("msgArray") or []
            except Exception as e:
                errs.append(repr(e))
                return []
    parts = await asyncio.gather(*(batch(chs[i:i + 100]) for i in range(0, len(chs), 100)))
    items = []
    for m in (x for p in parts for x in p):
        code = m.get("c")
        prev, z = _num(m.get("y")), _num(m.get("z"))
        if z is None:  # 尚無成交價時用最佳買價
            z = _num((m.get("b") or "").split("_")[0])
        if not code or not prev or z is None:
            continue
        up, dn, hi = _num(m.get("u")), _num(m.get("w")), _num(m.get("h"))
        if up is None or dn is None:
            up, dn = limit_prices(prev)
        lots = _i(m.get("v"))
        u = info.get(code, {})
        avg5 = float(u.get("avg5") or 0) / 1000
        items.append({"code": code, "name": m.get("n") or u.get("name"), "market": "TPEX" if m.get("ex") == "otc" else "TWSE",
                      "price": z, "prev": prev, "change": round(z - prev, 2), "pct": round((z - prev) / prev * 100, 2),
                      "vol_lots": lots, "turnover_b": round(z * lots * 1000 / 1e8, 2),
                      "limit_up": z >= up, "limit_down": z <= dn,
                      "touched_limit_up": bool(hi is not None and hi >= up and z < up),
                      "vol_ratio": round(lots / avg5, 1) if avg5 else None})
    src_err = "; ".join(errs[:2])
    if not items:  # 休市日／盤前 MIS 價格欄為 "-"：改用 recent.parquet 最近一日收盤
        items = await _radar_items_from_parquet()
        if not items:
            raise RuntimeError("MIS 與 price 皆無資料 " + src_err)
        src_err = (src_err + "; " if src_err else "") + "MIS 無即時價（非交易時段），改用最近一日收盤資料"
    by_t = lambda x: -x["turnover_b"]
    lu = sorted([x for x in items if x["limit_up"]], key=by_t)
    ld = sorted([x for x in items if x["limit_down"]], key=by_t)
    near = sorted([x for x in items if not x["limit_up"] and (x["touched_limit_up"] or x["pct"] >= 7)], key=lambda x: -x["pct"])
    surge = sorted([x for x in items if (x["vol_ratio"] or 0) >= 2 and x["vol_lots"] >= 1000], key=lambda x: -(x["vol_ratio"] or 0))
    return {"updated_at": _now().strftime("%Y-%m-%d %H:%M:%S"), "is_intraday": is_intraday(),
            "limit_up": lu, "near_limit": near[:50], "vol_surge": surge[:50], "limit_down": ld,
            "stale": False, "source_error": src_err}


async def intraday_radar(force: bool = False) -> dict:
    st = _st()
    live = is_intraday()
    out = await cached("radar:v1", 60 if live else 1800, _radar_build, force)
    if out:
        st.cache_set("radar:last", {"v": out}, 7 * 86400)
        out = dict(out, is_intraday=live)
        if not live:
            out["note"] = "非盤中：顯示最近一次（收盤後）結果"
        return out
    last = (st.cache_get("radar:last") or {}).get("v")
    if last:
        return dict(last, stale=True, is_intraday=live, source_error="證交所 MIS 抓取失敗，顯示最近一次結果")
    return {"updated_at": _now().strftime("%Y-%m-%d %H:%M:%S"), "is_intraday": live, "limit_up": [], "near_limit": [],
            "vol_surge": [], "limit_down": [], "stale": True, "source_error": "證交所 MIS 抓取失敗且無先前結果"}
