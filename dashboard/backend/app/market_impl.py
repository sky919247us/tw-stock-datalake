"""大盤法人／信用交易（/api/market、歷史、排行的融資與上櫃部分）。

上游：
  TWSE  BFI82U（三大法人買賣金額）、MI_MARGN selectType=MS（信用交易統計）、FMTQIK（月成交值＋加權指數）
  TPEx  insti/summary（三大法人彙總）、margin/balance（融資融券餘額＋合計）、afterTrading/tradingIndex（月成交值＋櫃買指數）
        insti/dailyTrade（個股三大法人，排行用）
precompute.py 也呼叫這裡的函式產生歷史 JSON。上游失敗一律回 None，不丟例外。
"""
from __future__ import annotations

import asyncio
import datetime as dt
import time
from typing import Any

from .stock_impl import TZ, _get, _int, _num, cached

TWSE = "https://www.twse.com.tw/rwd/zh"
TPEX = "https://www.tpex.org.tw/www/zh-tw"

# ---------------------------------------------------------------- 節流（同一主機請求間隔）
GAP = {"twse": 1.5, "tpex": 1.0}
_next_slot: dict[str, float] = {}


async def _throttled(host: str, url: str, **kw):
    now = time.monotonic()
    slot = max(now, _next_slot.get(host, 0.0))
    _next_slot[host] = slot + GAP[host]
    if slot > now:
        await asyncio.sleep(slot - now)
    r = await _get(url, **kw)
    return r.json()


def _ymd(d: str) -> str:
    """'2026-12-04' / '20261204' -> '20261204'"""
    return d.replace("-", "").replace("/", "")[:8]


def _iso(d: str) -> str:
    d = _ymd(d)
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def _slash(d: str) -> str:
    d = _ymd(d)
    return f"{d[:4]}/{d[4:6]}/{d[6:]}"


def weekdays_back(start: str = "", n: int = 8) -> list[str]:
    """從 start（含，預設今天台北時間）往回 n 個平日，YYYYMMDD。"""
    base = dt.datetime.strptime(_ymd(start), "%Y%m%d").date() if start else dt.datetime.now(TZ).date()
    out, d = [], base
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.strftime("%Y%m%d"))
        d -= dt.timedelta(days=1)
    return out


def _bs(buy, sell, net=None) -> dict:
    b, s = _int(buy) or 0, _int(sell) or 0
    return {"buy": b, "sell": s, "net": _int(net) if net is not None else b - s}


def _add(*xs: dict) -> dict:
    return {k: sum(x.get(k) or 0 for x in xs) for k in xs[0]}


# ---------------------------------------------------------------- 月資料（成交值、指數收盤）
async def month_stats(market: str, d: str) -> dict[str, dict] | None:
    """{YYYY-MM-DD: {turnover(元), close}}；月份取自 d。"""
    ym = _ymd(d)[:6]

    async def fetch():
        out = {}
        if market == "twse":
            j = await _throttled("twse", f"{TWSE}/afterTrading/FMTQIK", params={"date": ym + "01", "response": "json"})
            if j.get("stat") != "OK":
                return None
            for x in j.get("data", []):
                from .stock_impl import _roc_to_iso
                out[_roc_to_iso(x[0])] = {"turnover": _int(x[2]), "close": _num(x[4])}
        else:
            j = await _throttled("tpex", f"{TPEX}/afterTrading/tradingIndex",
                                 params={"date": f"{ym[:4]}/{ym[4:]}/01", "response": "json"})
            from .stock_impl import _roc_to_iso
            for t in j.get("tables", []):
                for x in t.get("data", []):
                    k = _int(x[2])
                    out[_roc_to_iso(x[0])] = {"turnover": k * 1000 if k is not None else None, "close": _num(x[4])}
        return out or None

    cur = dt.datetime.now(TZ).strftime("%Y%m")
    return await cached(f"mkt:month:{market}:{ym}", 1800 if ym >= cur else 86400 * 7, fetch)


# ---------------------------------------------------------------- 單日：三大法人金額
async def insti_day(market: str, d: str) -> dict | None:
    """回 sample 的 insti 物件（不含 turnover/ratio_pct）；該日無資料回 None。"""
    async def fetch():
        if market == "twse":
            j = await _throttled("twse", f"{TWSE}/fund/BFI82U",
                                 params={"dayDate": _ymd(d), "type": "day", "response": "json"})
            if j.get("stat") != "OK" or not j.get("data"):
                return None
            rows = {x[0].strip(): x for x in j["data"]}
            pick = lambda key: next((v for k, v in rows.items() if k.startswith(key)), None)  # noqa: E731
            title = j.get("title", "")
        else:
            j = await _throttled("tpex", f"{TPEX}/insti/summary",
                                 params={"type": "Daily", "date": _slash(d), "response": "json"})
            t = (j.get("tables") or [{}])[0]
            if not t.get("data"):
                return None
            rows = {x[0].replace("　", "").strip(): x for x in t["data"]}
            pick = lambda key: next((v for k, v in rows.items() if k.startswith(key)), None)  # noqa: E731
            title = t.get("subtitle", "")
            if _ymd(j.get("date", "")) != _ymd(d):
                return None
        f = pick("外資及陸資(不含") or pick("外資及陸資")
        tr, ds, dh = pick("投信"), pick("自營商(自行"), pick("自營商(避險")
        tot = pick("合計") or pick("三大法人合計")
        if not (f and tr and ds and dh and tot):
            return None
        o = {"available": True, "date": _iso(d), "title": title,
             "foreign": _bs(*f[1:4]), "trust": _bs(*tr[1:4]),
             "dealer_self": _bs(*ds[1:4]), "dealer_hedge": _bs(*dh[1:4]), "total": _bs(*tot[1:4])}
        o["dealer"] = _add(o["dealer_self"], o["dealer_hedge"])
        return o

    return await cached(f"mkt:insti:{market}:{_ymd(d)}", 86400, fetch)


# ---------------------------------------------------------------- 單日：信用交易統計
async def margin_day(market: str, d: str) -> dict | None:
    def blk(prev, buy, sell, repay, bal):
        p, b = _int(prev), _int(bal)
        return {"buy": _int(buy), "sell": _int(sell), "repay": _int(repay), "prev_balance": p, "balance": b,
                "change": None if p is None or b is None else b - p}

    async def fetch():
        if market == "twse":
            j = await _throttled("twse", f"{TWSE}/marginTrading/MI_MARGN",
                                 params={"date": _ymd(d), "selectType": "MS", "response": "json"})
            if j.get("stat") != "OK":
                return None
            t = next((t for t in j.get("tables", []) if "信用交易統計" in t.get("title", "")), None)
            if not t or len(t.get("data", [])) < 3:
                return None
            rows = {x[0].strip(): x for x in t["data"]}
            ml, sl, ma = (next(v for k, v in rows.items() if k.startswith(p)) for p in ("融資(", "融券(", "融資金額"))
            return {"available": True, "date": _iso(d),
                    "margin_lots": blk(ml[4], ml[1], ml[2], ml[3], ml[5]),
                    "short_lots": blk(sl[4], sl[1], sl[2], sl[3], sl[5]),
                    "margin_amount_k": blk(ma[4], ma[1], ma[2], ma[3], ma[5])}
        j = await _throttled("tpex", f"{TPEX}/margin/balance", params={"date": _slash(d), "response": "json"})
        t = (j.get("tables") or [{}])[0]
        if _ymd(j.get("date", "")) != _ymd(d) or not t.get("summary"):
            return None
        sm = {x[1].strip(): x for x in t["summary"]}
        lots = next((v for k, v in sm.items() if "張" in k), None)
        amt = next((v for k, v in sm.items() if "融資金" in k), None)
        if not lots or not amt:
            return None
        return {"available": True, "date": _iso(d),
                "margin_lots": blk(lots[2], lots[3], lots[4], lots[5], lots[6]),
                # 欄位順序：前券餘額, 券賣, 券買, 券償, 券餘額
                "short_lots": blk(lots[10], lots[12], lots[11], lots[13], lots[14]),
                "margin_amount_k": blk(amt[2], amt[3], amt[4], amt[5], amt[6])}

    return await cached(f"mkt:margin:{market}:{_ymd(d)}", 86400, fetch)


async def _first(fn, market: str, dates: list[str]):
    for d in dates:
        r = await fn(market, d)
        if r:
            return r
    return None


# ---------------------------------------------------------------- /api/market
UNAVAIL = {"available": False}


async def market(date: str = "", force: bool = False) -> dict:
    q = "" if date in ("", "latest") else date
    key = f"mkt:market:{_ymd(q) if q else 'latest'}"
    if not force:
        hit = _st_cache_get(key)
        if hit:
            return hit
    dates = weekdays_back(q, 8)
    sources: dict[str, str] = {}
    out: dict[str, Any] = {"query_date": q or "latest"}
    for m, label in (("twse", "TWSE"), ("tpex", "TPEX")):
        insti = await _first(insti_day, m, dates)
        if insti:
            insti = dict(insti)
            ms = (await month_stats(m, insti["date"])) or {}
            to = (ms.get(insti["date"]) or {}).get("turnover")
            insti["turnover"] = to
            if to:
                insti["ratio_pct"] = {k: round((insti[k]["buy"] + insti[k]["sell"]) / 2 / to * 100, 1)
                                      for k in ("foreign", "trust", "dealer", "dealer_self", "dealer_hedge", "total")}
            sources[f"{label}_insti"] = "證交所 BFI82U" if m == "twse" else "櫃買中心 三大法人日彙總"
        else:
            sources[f"{label}_insti"] = "抓取失敗或查無資料"
        margin = await _first(margin_day, m, dates)
        sources[f"{label}_margin"] = (("證交所 MI_MARGN 信用交易統計" if m == "twse" else "櫃買中心 融資融券餘額合計")
                                      if margin else "抓取失敗或查無資料")
        out[m] = {"insti": insti or dict(UNAVAIL), "margin": margin or dict(UNAVAIL)}
    ti, pi = out["twse"]["insti"], out["tpex"]["insti"]
    tm, pm = out["twse"]["margin"], out["tpex"]["margin"]
    ci = {"available": bool(ti.get("available") and pi.get("available"))}
    if ci["available"]:
        for k in ("foreign", "trust", "dealer", "total"):
            ci[k] = _add(ti[k], pi[k])
    cm = {"available": bool(tm.get("available") and pm.get("available"))}
    if cm["available"]:
        for k in ("margin_lots", "short_lots", "margin_amount_k"):
            cm[k] = {f: (tm[k].get(f) or 0) + (pm[k].get(f) or 0) for f in tm[k]}
    out["combined"] = {"insti": ci, "margin": cm}
    out["sources"] = sources
    ok = all(out[m][x].get("available") for m in ("twse", "tpex") for x in ("insti", "margin"))
    _st_cache_set(key, out, (600 if not q else 86400) if ok else 120)
    return out


def _st_cache_get(key):
    from .stock_impl import _st
    return _st().cache_get(key)


def _st_cache_set(key, v, ttl):
    from .stock_impl import _st
    _st().cache_set(key, v, ttl)


# ---------------------------------------------------------------- 歷史（億元）
def insti_hist_row(insti: dict, close) -> dict:
    yi = lambda v: round((v or 0) / 1e8, 2)  # noqa: E731
    return {"date": insti["date"], **{k: yi(insti[k]["net"]) for k in
            ("foreign", "trust", "dealer_self", "dealer_hedge", "dealer", "total")}, "close": close}


def margin_hist_row(margin: dict, close) -> dict:
    a = margin["margin_amount_k"]
    return {"date": margin["date"], "change": round((a.get("change") or 0) / 1e5, 2),
            "balance": round((a.get("balance") or 0) / 1e5, 2), "close": close}


async def history_days(kind: str, market: str, dates: list[str]) -> list[dict]:
    """逐日抓 dates（YYYYMMDD）並轉成歷史列；抓不到的日子略過。"""
    fn = insti_day if kind == "insti" else margin_day
    rows = []
    for d in dates:
        r = await fn(market, d)
        if not r:
            continue
        ms = (await month_stats(market, r["date"])) or {}
        close = (ms.get(r["date"]) or {}).get("close")
        rows.append(insti_hist_row(r, close) if kind == "insti" else margin_hist_row(r, close))
    return sorted(rows, key=lambda x: x["date"])


async def trading_days(market: str, n: int) -> list[str]:
    """由月成交資訊取得最近 n 個交易日（舊到新，YYYYMMDD）。"""
    today = dt.datetime.now(TZ).date()
    out: list[str] = []
    y, mth = today.year, today.month
    for _ in range(12):
        ms = await month_stats(market, f"{y:04d}{mth:02d}01")
        out = sorted({_ymd(k) for k in (ms or {})} | set(out))
        if len(out) >= n:
            break
        y, mth = (y - 1, 12) if mth == 1 else (y, mth - 1)
    return out[-n:]


async def live_history(kind: str, market: str, n: int = 5) -> list[dict]:
    """precomputed 不存在時的後備：即時抓最近 n 個平日。"""
    async def fetch():
        return await history_days(kind, market, list(reversed(weekdays_back("", n + 2))))
    return (await cached(f"mkt:livehist:{kind}:{market}", 1800, fetch)) or []


# ---------------------------------------------------------------- 上櫃個股三大法人（排行）
async def tpex_insti_stocks(d: str) -> list[dict] | None:
    async def fetch():
        j = await _throttled("tpex", f"{TPEX}/insti/dailyTrade",
                             params={"type": "Daily", "sect": "EW", "date": _slash(d), "response": "json"})
        t = (j.get("tables") or [{}])[0]
        if _ymd(j.get("date", "")) != _ymd(d) or not t.get("data"):
            return None
        iso = _iso(d)
        out = []
        for x in t["data"]:
            if len(x) < 24:
                continue
            out.append({"code": x[0].strip(), "name": x[1].strip(), "market": "TPEX", "market_label": "上櫃",
                        "date": iso, "foreign_buy": _int(x[2]), "foreign_sell": _int(x[3]),
                        "foreign_net": _int(x[4]), "trust_buy": _int(x[11]), "trust_sell": _int(x[12]),
                        "trust_net": _int(x[13]), "dealer_net": _int(x[22]), "dealer_self_net": _int(x[16]),
                        "dealer_hedge_net": _int(x[19]), "total_net": _int(x[23])})
        return out or None
    return await cached(f"mkt:tpexinsti:{_ymd(d)}", 1800, fetch)


def insti_rank(rows: list[dict], top: int) -> dict:
    out = {}
    for key in ("total", "foreign", "trust", "dealer"):
        col = f"{key}_net"
        vals = [r for r in rows if r.get(col) is not None]
        out[key] = {"buy": sorted([r for r in vals if r[col] > 0], key=lambda r: -r[col])[:top],
                    "sell": sorted([r for r in vals if r[col] < 0], key=lambda r: r[col])[:top]}
    return out


async def tpex_margin_day_stocks(d: str) -> dict | None:
    """指定日期的上櫃個股融資融券（rwd）；欄位同 stock_impl.tpex_margin_all。"""
    async def fetch():
        j = await _throttled("tpex", f"{TPEX}/margin/balance", params={"date": _slash(d), "response": "json"})
        t = (j.get("tables") or [{}])[0]
        if _ymd(j.get("date", "")) != _ymd(d) or not t.get("data"):
            return None
        out = {}
        for x in t["data"]:
            code = x[0].strip()
            mp, mb, sp, sb = _int(x[2]), _int(x[6]), _int(x[10]), _int(x[14])
            out[code] = {"code": code, "name": x[1].strip(), "date": _iso(d),
                         "margin_buy": _int(x[3]), "margin_sell": _int(x[4]), "margin_repay": _int(x[5]),
                         "margin_prev": mp, "margin_balance": mb, "margin_limit": _int(x[9]),
                         "margin_change": None if mb is None or mp is None else mb - mp,
                         "margin_usage_pct": _num(x[8]),
                         "short_sell": _int(x[11]), "short_buy": _int(x[12]), "short_repay": _int(x[13]),
                         "short_prev": sp, "short_balance": sb, "short_limit": _int(x[17]),
                         "short_change": None if sb is None or sp is None else sb - sp,
                         "offset": _int(x[18]), "market": "TPEX", "market_label": "上櫃"}
        return out
    return await cached(f"mkt:tpexmargin:{_ymd(d)}", 1800, fetch)


def margin_rank(allm: dict | None, top: int, include_etf: bool) -> tuple[list, list, str | None]:
    rows = [r for r in (allm or {}).values() if r.get("margin_change") is not None
            and (include_etf or not r["code"].startswith("00"))]
    inc = sorted([r for r in rows if r["margin_change"] > 0], key=lambda r: -r["margin_change"])[:top]
    dec = sorted([r for r in rows if r["margin_change"] < 0], key=lambda r: r["margin_change"])[:top]
    date = next((r.get("date") for r in rows), None)
    return inc, dec, date
