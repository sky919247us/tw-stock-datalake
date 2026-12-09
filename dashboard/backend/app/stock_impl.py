"""個股分頁各端點的資料組裝（routers/stock.py 呼叫）。

原則：每個上游都先查 store 快取；上游失敗不丟例外，回空資料並在 sources 註明。
金額單位照原站：法人買賣超為「股」，融資券為「張」，當沖股數為「股」。
"""
from __future__ import annotations

import asyncio
import csv
import datetime as dt
import email.utils
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Any, Awaitable, Callable

from starlette.concurrency import run_in_threadpool

from .db import store as _default_store  # noqa: F401  (實際用 _st() 取最新的 store)
from .sources.http import client

TZ = dt.timezone(dt.timedelta(hours=8))
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def _st():
    from . import db
    return db.store


# ---------------------------------------------------------------- 共用工具
async def cached(key: str, ttl: int, fn: Callable[[], Awaitable[Any]], force: bool = False):
    """快取包裝。fn 拋例外時回 None 且不快取。"""
    st = _st()
    if not force:
        hit = st.cache_get(key)
        if hit is not None:
            return hit.get("v")
    try:
        v = await fn()
    except Exception as e:  # 上游失敗
        print(f"[stock_impl] {key} 失敗: {e!r}")
        return None
    if v is not None:
        st.cache_set(key, {"v": v}, ttl)
    return v


async def _get(url: str, **kw):
    headers = {"User-Agent": BROWSER_UA, **kw.pop("headers", {})}
    r = await client().get(url, headers=headers, **kw)
    r.raise_for_status()
    return r


def _num(s) -> float | None:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _int(s) -> int | None:
    v = _num(s)
    return None if v is None else int(round(v))


def _roc_to_iso(s: str) -> str:
    """'1151204' / '115/12/04' / '115年12月04日' -> '2026-12-04'"""
    d = re.findall(r"\d+", s or "")
    if len(d) == 1 and len(d[0]) == 7:
        d = [d[0][:3], d[0][3:5], d[0][5:]]
    if len(d) < 3:
        return ""
    return f"{int(d[0]) + 1911:04d}-{int(d[1]):02d}-{int(d[2]):02d}"


async def sql(q: str, params: list | None = None) -> list[dict]:
    st = _st()
    if not hasattr(st, "sql"):
        return []
    try:
        return await run_in_threadpool(st.sql, q, params or [])
    except Exception as e:
        print(f"[stock_impl] sql 失敗: {e!r}")
        return []


async def meta(code: str) -> dict:
    rows = await sql("SELECT name, market FROM price WHERE code=? ORDER BY date DESC LIMIT 1", [code])
    if not rows:
        return {}
    m = rows[0]["market"]
    return {"name": rows[0]["name"], "market": "TPEX" if m == "TPEx" else m,
            "market_label": "上櫃" if m == "TPEx" else "上市"}


async def trade_dates(n: int = 6) -> list[str]:
    """最近 n 個交易日（新到舊，YYYYMMDD），以 store 的 price 為準；store 無資料時用日曆往回推平日。"""
    rows = await sql("""SELECT DISTINCT strftime(CAST(date AS DATE), '%Y%m%d') AS d FROM price
                        ORDER BY d DESC LIMIT ?""", [n])
    out = [r["d"] for r in rows]
    today = dt.datetime.now(TZ).date()
    cands = []
    for i in range(0, 10):
        d = today - dt.timedelta(days=i)
        if d.weekday() < 5:
            cands.append(d.strftime("%Y%m%d"))
    # 盤後資料可能比 datalake 新：先試日曆上的近幾個平日，再試 datalake 交易日
    seen, res = set(), []
    for d in cands[:3] + out:
        if d not in seen:
            seen.add(d)
            res.append(d)
    return res[: n + 3]


def is_etf(code: str) -> bool:
    return code.startswith("00")


# ---------------------------------------------------------------- 融資融券（整市場）
async def _twse_margin_day(d: str) -> dict | None:
    r = await _get("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",
                   params={"date": d, "selectType": "ALL", "response": "json"})
    j = r.json()
    if j.get("stat") != "OK":
        return None
    tbl = next((t for t in j.get("tables", []) if "彙總" in t.get("title", "")), None)
    if not tbl or not tbl.get("data"):
        return None
    out = {}
    for x in tbl["data"]:
        code = x[0].strip()
        mb, mp, ml = _int(x[6]), _int(x[5]), _int(x[7])
        out[code] = {
            "code": code, "name": x[1].strip(), "date": f"{d[:4]}-{d[4:6]}-{d[6:]}",
            "margin_buy": _int(x[2]), "margin_sell": _int(x[3]), "margin_repay": _int(x[4]),
            "margin_prev": mp, "margin_balance": mb, "margin_limit": ml,
            "margin_change": None if mb is None or mp is None else mb - mp,
            "margin_usage_pct": round(mb / ml * 100, 2) if mb is not None and ml else None,
            "short_buy": _int(x[8]), "short_sell": _int(x[9]), "short_repay": _int(x[10]),
            "short_prev": _int(x[11]), "short_balance": _int(x[12]), "short_limit": _int(x[13]),
            "short_change": None if _int(x[12]) is None or _int(x[11]) is None else _int(x[12]) - _int(x[11]),
            "offset": _int(x[14]), "market": "TWSE", "market_label": "上市",
        }
    return out


async def twse_margin_all() -> dict | None:
    async def fetch():
        for d in await trade_dates(4):
            res = await _twse_margin_day(d)
            if res:
                return res
        return None
    return await cached("impl:twse_margin", 1800, fetch)


async def tpex_margin_all() -> dict | None:
    async def fetch():
        r = await _get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance")
        out = {}
        for x in r.json():
            code = x["SecuritiesCompanyCode"].strip()
            mb, mp, sb, sp = (_int(x.get(k)) for k in ("MarginPurchaseBalance", "MarginPurchaseBalancePreviousDay",
                                                         "ShortSaleBalance", "ShortSaleBalancePreviousDay"))
            out[code] = {
                "code": code, "name": x["CompanyName"].strip(), "date": _roc_to_iso(x["Date"]),
                "margin_buy": _int(x.get("MarginPurchase")), "margin_sell": _int(x.get("MarginSales")),
                "margin_repay": _int(x.get("CashRedemption")), "margin_prev": mp, "margin_balance": mb,
                "margin_limit": _int(x.get("MarginPurchaseQuota")),
                "margin_change": None if mb is None or mp is None else mb - mp,
                "margin_usage_pct": _num(x.get("MarginPurchaseUtilizationRate")),
                "short_buy": _int(x.get("ShortConvering")), "short_sell": _int(x.get("ShortSale")),
                "short_repay": _int(x.get("StockRedemption")), "short_prev": sp, "short_balance": sb,
                "short_limit": _int(x.get("ShortSaleQuota")),
                "short_change": None if sb is None or sp is None else sb - sp,
                "offset": _int(x.get("Offsetting")), "market": "TPEX", "market_label": "上櫃",
            }
        return out or None
    return await cached("impl:tpex_margin", 1800, fetch)


# ---------------------------------------------------------------- /api/stock
async def stock(code: str, date: str = "") -> dict | None:
    m = await meta(code)
    if not m:
        return None
    mk = m["market"]
    q_date = date.replace("-", "")
    params = [code]
    cond = ""
    if re.fullmatch(r"\d{8}", q_date):
        cond = " AND date <= CAST(? AS DATE)"
        params.append(f"{q_date[:4]}-{q_date[4:6]}-{q_date[6:]}")
    rows = await sql(f"""SELECT strftime(CAST(date AS DATE), '%Y-%m-%d') AS date, foreign_net, trust_net,
                        dealer_net, total_net FROM insti WHERE code=?{cond} ORDER BY date DESC LIMIT 1""", params)
    dates = await sql("""SELECT market, strftime(CAST(max(date) AS DATE), '%Y-%m-%d') AS d FROM insti GROUP BY market""")
    dmap = {r["market"]: r["d"] for r in dates}
    errors, sources = {}, {}
    insti = None
    if rows:
        r = rows[0]
        insti = {"code": code, "name": m["name"], "market": mk, "market_label": m["market_label"], "date": r["date"],
                 "foreign_buy": None, "foreign_sell": None, "foreign_net": _int(r["foreign_net"]),
                 "trust_buy": None, "trust_sell": None, "trust_net": _int(r["trust_net"]),
                 "dealer_net": _int(r["dealer_net"]), "dealer_self_net": None, "dealer_hedge_net": None,
                 "total_net": _int(r["total_net"])}
        sources[f"{'TWSE' if mk == 'TWSE' else 'TPEX'}_insti"] = f"tw-stock-datalake {r['date']}（僅買賣超淨額）"
    else:
        errors["insti"] = "查無三大法人資料"
    allm = await (twse_margin_all() if mk == "TWSE" else tpex_margin_all())
    margin = (allm or {}).get(code)
    key = f"{'TWSE' if mk == 'TWSE' else 'TPEX'}_margin"
    if margin:
        margin = {**margin, "name": m["name"]}
        sources[key] = "證交所 MI_MARGN" if mk == "TWSE" else "櫃買中心 OpenAPI tpex_mainboard_margin_balance"
    else:
        errors["margin"] = "融資融券資料抓取失敗或此標的無信用交易" if allm is None else "此標的無信用交易資料"
        sources[key] = "抓取失敗" if allm is None else "無資料"
    return {"code": code, "name": m["name"], "market": mk, "market_label": m["market_label"],
            "insti": insti, "margin": margin,
            "meta": {"twse_insti_date": dmap.get("TWSE"), "tpex_insti_date": dmap.get("TPEx")},
            "errors": errors, "fallback": False, "sources": sources}


# ---------------------------------------------------------------- /api/stock-extra
async def twse_daytrade_all() -> dict | None:
    async def fetch():
        for d in await trade_dates(4):
            r = await _get("https://www.twse.com.tw/rwd/zh/dayTrading/TWTB4U",
                           params={"date": d, "selectType": "All", "response": "json"})
            j = r.json()
            if j.get("stat") != "OK" or len(j.get("tables", [])) < 2:
                continue
            iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            return {x[0].strip(): {"date": iso, "suspended": bool(x[2].strip()), "shares": _int(x[3]),
                                   "buy_amount": _int(x[4]), "sell_amount": _int(x[5])}
                    for x in j["tables"][1]["data"]}
        return None
    return await cached("impl:twse_daytrade", 3600, fetch)


async def tdcc_all() -> dict | None:
    async def fetch():
        r = await _get("https://opendata.tdcc.com.tw/getOD.ashx?id=1-5", timeout=60)
        txt = r.content.decode("utf-8-sig", "replace")
        out: dict[str, dict] = {}
        for row in csv.reader(io.StringIO(txt)):
            if len(row) < 6 or not row[2].isdigit():
                continue
            code = row[1].strip()
            if not (code[:1].isdigit() and len(code) <= 6):
                continue
            lv = int(row[2])
            if lv > 15:
                continue
            e = out.setdefault(code, {"date": row[0], "lv": {}})
            e["lv"][lv] = (int(row[3] or 0), float(row[5] or 0))
        return out
    return await cached("impl:tdcc", 86400, fetch)


def _tdcc_summary(e: dict) -> dict:
    lv = e["lv"]

    def agg(levels):
        return (round(sum(lv.get(i, (0, 0))[1] for i in levels), 2), sum(lv.get(i, (0, 0))[0] for i in levels))
    gt1000, gt400, lt10 = agg([15]), agg(range(12, 16)), agg(range(1, 4))
    d = e["date"]
    return {"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "total_holders": sum(v[0] for v in lv.values()),
            "gt1000_pct": gt1000[0], "gt1000_holders": gt1000[1], "gt400_pct": gt400[0], "gt400_holders": gt400[1],
            "lt10_pct": lt10[0], "lt10_holders": lt10[1],
            "dist": [list(agg([15])), list(agg(range(12, 15))), list(agg(range(10, 12))),
                     list(agg(range(4, 10))), list(agg(range(2, 4))), list(agg([1]))]}


async def valuation_all(market: str) -> dict | None:
    async def fetch_twse():
        for d in await trade_dates(4):
            r = await _get("https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d",
                           params={"date": d, "selectType": "ALL", "response": "json"})
            j = r.json()
            if j.get("stat") == "OK" and j.get("data"):
                iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
                return {x[0].strip(): {"date": iso, "close": _num(x[2]), "pe": _num(x[5]),
                                       "yield_pct": _num(x[3]), "pb": _num(x[6])} for x in j["data"]}
        return None

    async def fetch_tpex():
        r = await _get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis")
        return {x["SecuritiesCompanyCode"].strip(): {"date": _roc_to_iso(x["Date"]), "close": None,
                                                      "pe": _num(x.get("PriceEarningRatio")),
                                                      "yield_pct": _num(x.get("YieldRatio")),
                                                      "pb": _num(x.get("PriceBookRatio"))} for x in r.json()} or None
    if market == "TWSE":
        return await cached("impl:val_twse", 6 * 3600, fetch_twse)
    return await cached("impl:val_tpex", 6 * 3600, fetch_tpex)


async def revenue_latest(market: str) -> dict | None:
    url = ("https://openapi.twse.com.tw/v1/opendata/t187ap05_L" if market == "TWSE"
           else "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O")

    async def fetch():
        r = await _get(url)
        out = {}
        for x in r.json():
            ym = x.get("資料年月", "")
            out[x["公司代號"].strip()] = {
                "ym": f"{ym[:-2]}/{ym[-2:]}" if len(ym) >= 4 else ym, "industry": x.get("產業別", ""),
                "revenue_k": _int(x.get("營業收入-當月營收")),
                "mom_pct": None if _num(x.get("營業收入-上月比較增減(%)")) is None else round(_num(x.get("營業收入-上月比較增減(%)")), 2),
                "yoy_pct": None if _num(x.get("營業收入-去年同月增減(%)")) is None else round(_num(x.get("營業收入-去年同月增減(%)")), 2),
                "cum_yoy_pct": None if _num(x.get("累計營業收入-前期比較增減(%)")) is None else round(_num(x.get("累計營業收入-前期比較增減(%)")), 2),
            }
        return out or None
    return await cached(f"impl:rev_latest_{market}", 6 * 3600, fetch)


async def twse_foreign_all() -> dict | None:
    async def fetch():
        for d in await trade_dates(4):
            r = await _get("https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS",
                           params={"date": d, "selectType": "ALLBUT0999", "response": "json"})
            j = r.json()
            if j.get("stat") == "OK" and j.get("data"):
                return {x[0].strip(): {"date": f"{d[4:6]}/{d[6:]}", "issued": _int(x[3]),
                                       "foreign_shares": _int(x[5]), "foreign_pct": _num(x[7])} for x in j["data"]}
        return None
    return await cached("impl:twse_qfiis", 6 * 3600, fetch)


async def stock_extra(code: str) -> dict:
    m = await meta(code)
    mk = m.get("market", "TWSE")
    sources: dict[str, str] = {}
    out: dict[str, Any] = {"code": code, "sources": sources, "day_trading": None, "tdcc": None,
                           "ownership": None, "valuation": None, "revenue": None, "news": []}
    dt_all, td_all, val_all, rev_all = await asyncio.gather(
        twse_daytrade_all() if mk == "TWSE" else asyncio.sleep(0, None),
        tdcc_all(), valuation_all(mk), revenue_latest(mk))
    if mk == "TWSE":
        out["day_trading"] = (dt_all or {}).get(code)
        sources["TWSE_day_trading"] = "證交所 TWTB4U" if dt_all else "抓取失敗"
    else:
        sources["TPEX_day_trading"] = "上櫃個股當沖量無免費 API，未收錄"
    if td_all and code in td_all:
        out["tdcc"] = _tdcc_summary(td_all[code])
    sources["tdcc"] = "集保 OpenData 1-5" if td_all else "抓取失敗"
    v = (val_all or {}).get(code)
    if v:
        out["valuation"] = {"date": v["date"], "pe": v["pe"], "yield_pct": v["yield_pct"], "pb": v["pb"]}
    sources["valuation"] = ("證交所 BWIBBU_d" if mk == "TWSE" else "櫃買 OpenAPI peratio_analysis") if val_all else "抓取失敗"
    rv = (rev_all or {}).get(code)
    if rv:
        out["revenue"] = {k: rv[k] for k in ("ym", "industry", "revenue_k", "mom_pct", "yoy_pct")}
    sources["revenue"] = "公開資訊觀測站 OpenAPI（最新一期）" if rev_all else "抓取失敗"
    if mk == "TWSE":
        fq = await twse_foreign_all()
        f = (fq or {}).get(code)
        if f and f.get("issued"):
            items = [{"label": "外資持股", "lots": round(f["foreign_shares"] / 1000), "pct": f["foreign_pct"]}]
            mg = ((await twse_margin_all()) or {}).get(code)
            if mg and mg.get("margin_balance") is not None:
                items.append({"label": "融資餘額", "lots": mg["margin_balance"],
                              "pct": round(mg["margin_balance"] * 1000 / f["issued"] * 100, 2)})
            out["ownership"] = {"date": f["date"], "items": items}
            sources["ownership"] = "證交所 MI_QFIIS（董監／投信／自營商持股未收錄）"
    return out


# ---------------------------------------------------------------- /api/stock-fundamentals
async def _mops_month(market: str, y: int, mth: int) -> dict | None:
    """公開資訊觀測站月營收彙總表（全市場一頁），回 {code: (當月營收, 上月比較%, 去年同月%, 累計yoy%)}。"""
    kind = "sii" if market == "TWSE" else "otc"
    url = f"https://mopsov.twse.com.tw/nas/t21/{kind}/t21sc03_{y - 1911}_{mth}_0.html"

    async def fetch():
        r = await _get(url, timeout=40)
        html = r.content.decode("big5", "replace")

        def parse():
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")
            res = {}
            for tr in soup.find_all("tr"):
                tds = [td.get_text(strip=True) for td in tr.find_all("td", recursive=False)]
                if len(tds) >= 10 and re.fullmatch(r"\d{4,6}[A-Z]?", tds[0]):
                    res[tds[0]] = [_num(tds[2]), _num(tds[5]), _num(tds[6]), _num(tds[9])]
            return res
        res = await run_in_threadpool(parse)
        return res or None
    now = dt.datetime.now(TZ)
    recent = (now.year * 12 + now.month) - (y * 12 + mth) <= 2
    return await cached(f"impl:mops_rev_{kind}_{y}_{mth}", 6 * 3600 if recent else 7 * 86400, fetch)


async def eps_latest(market: str) -> dict | None:
    url = ("https://openapi.twse.com.tw/v1/opendata/t187ap14_L" if market == "TWSE"
           else "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap14_O")

    async def fetch():
        r = await _get(url)
        out = {}
        for x in r.json():
            code = (x.get("公司代號") or x.get("SecuritiesCompanyCode") or "").strip()
            out[code] = {"year": int(x.get("年度") or x.get("Year") or 0) + 1911, "q": int(x.get("季別") or 0),
                         "eps": _num(x.get("基本每股盈餘(元)") or x.get("基本每股盈餘")),
                         "rev": _num(x.get("營業收入")), "op": _num(x.get("營業利益")),
                         "non_op": _num(x.get("營業外收入及支出")), "net": _num(x.get("稅後淨利"))}
        return out or None
    return await cached(f"impl:eps_{market}", 6 * 3600, fetch)


async def fundamentals(code: str, force: bool = False) -> dict:
    m = await meta(code)
    mk = m.get("market", "TWSE")
    out: dict[str, Any] = {"code": code, "revenues": [], "quarters": [], "margins": [], "ttm_eps": None,
                           "sources": {}}
    if is_etf(code):
        out["sources"]["note"] = "ETF 無營收／EPS"
        return out
    now = dt.datetime.now(TZ)
    months = []
    y, mth = now.year, now.month
    for _ in range(14):
        mth -= 1
        if mth == 0:
            y, mth = y - 1, 12
        months.append((y, mth))
    pages = await asyncio.gather(*[_mops_month(mk, yy, mm) for yy, mm in months])
    for (yy, mm), pg in zip(months, pages):
        row = (pg or {}).get(code)
        if not row or row[0] is None:
            continue
        out["revenues"].append({"ym": f"{yy}/{mm:02d}", "short_ym": f"{yy % 100:02d}/{mm:02d}", "rev_k": row[0],
                                "rev_yi": round(row[0] / 1e5, 2),
                                "mom_pct": None if row[1] is None else round(row[1], 2),
                                "yoy_pct": None if row[2] is None else round(row[2], 2),
                                "cum_yoy_pct": None if row[3] is None else round(row[3], 2)})
    out["revenues"] = out["revenues"][:12]
    out["sources"]["revenues"] = (f"公開資訊觀測站月營收彙總表（{len([p for p in pages if p])}/{len(pages)} 個月抓取成功）")
    if not out["revenues"]:  # MOPS 失敗時退回 OpenAPI 最新一期
        rv = ((await revenue_latest(mk)) or {}).get(code)
        if rv:
            yy, mm = rv["ym"].split("/")
            yy = int(yy) + 1911
            out["revenues"].append({"ym": f"{yy}/{mm}", "short_ym": f"{yy % 100:02d}/{mm}",
                                    "rev_k": float(rv["revenue_k"] or 0), "rev_yi": round((rv["revenue_k"] or 0) / 1e5, 2),
                                    "mom_pct": rv["mom_pct"], "yoy_pct": rv["yoy_pct"], "cum_yoy_pct": rv["cum_yoy_pct"]})
            out["sources"]["revenues"] = "公開資訊觀測站 OpenAPI（僅最新一期）"
    e = ((await eps_latest(mk)) or {}).get(code)
    if e and e["year"] > 1911:
        # t187ap14 為年度累計值（Q1~Qn），標示清楚避免誤認為單季
        qlab = f"{e['year']} {e['q']}Q" if e["q"] == 1 else f"{e['year']} 1-{e['q']}Q累計"
        sq = f"{e['year'] % 100:02d}{e['q']}Q" if e["q"] == 1 else f"{e['year'] % 100:02d}1-{e['q']}Q"
        out["quarters"].append({"quarter": qlab, "short_q": sq, "eps": e["eps"]})
        rev = e["rev"]
        if rev:
            def yi(v):
                return None if v is None else round(v / 1e5, 1)
            pretax = None if e["op"] is None or e["non_op"] is None else e["op"] + e["non_op"]
            out["margins"].append({"quarter": qlab, "short_q": sq, "gross_pct": None,
                                   "op_pct": None if e["op"] is None else round(e["op"] / rev * 100, 2),
                                   "net_pct": None if e["net"] is None else round(e["net"] / rev * 100, 2),
                                   "rev_yi": yi(rev), "cost_yi": None, "gross_yi": None, "opex_yi": None,
                                   "op_yi": yi(e["op"]), "non_op_yi": yi(e["non_op"]), "pretax_yi": yi(pretax),
                                   "tax_yi": None if pretax is None or e["net"] is None else yi(pretax - e["net"]),
                                   "tax_rate": None if not pretax or e["net"] is None else round((pretax - e["net"]) / pretax * 100, 1),
                                   "net_yi": yi(e["net"])})
        out["sources"]["quarters"] = "公開資訊觀測站 OpenAPI t187ap14（僅最新一季，數值為年度累計，未拆單季）"
    v = ((await valuation_all(mk)) or {}).get(code)
    if v and v.get("pe"):
        close = v.get("close")
        if close is None:
            rows = await sql("SELECT close FROM price WHERE code=? AND close IS NOT NULL ORDER BY date DESC LIMIT 1", [code])
            close = rows[0]["close"] if rows else None
        if close:
            out["ttm_eps"] = round(close / v["pe"], 2)
            out["sources"]["ttm_eps"] = "收盤價／本益比反推"
    return out


# ---------------------------------------------------------------- /api/stock-pe-history
async def pe_history(code: str) -> dict:
    st = _st()
    rows = []
    if hasattr(st, "aux_sql"):
        try:
            rows = await run_in_threadpool(st.aux_sql, "pe_history",
                                           "SELECT ym, close, ttm_eps, pe FROM pe_history WHERE code=? ORDER BY ym", [code])
        except Exception as e:
            print(f"[stock_impl] pe_history: {e!r}")
    months = [{"ym": r["ym"], "close": r["close"], "ttm_eps": None if r["ttm_eps"] is None else round(r["ttm_eps"], 2),
               "pe": None if r["pe"] is None else round(r["pe"], 2)} for r in rows][-12:]
    return {"code": code, "months": months,
            "sources": ["證交所個股日本益比（盤後預算 dashboard/pe_history.parquet；上櫃股未收錄）"]}


# ---------------------------------------------------------------- 新聞（Google News RSS）
async def google_news(q: str) -> list[dict] | None:
    async def fetch():
        r = await _get("https://news.google.com/rss/search",
                       params={"q": q, "hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"})
        root = ET.fromstring(r.content)
        items = []
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            src = (it.findtext("source") or "").strip()
            if src and title.endswith(" - " + src):
                title = title[: -len(src) - 3]
            ts, date = None, ""
            pd_ = it.findtext("pubDate")
            if pd_:
                try:
                    t = email.utils.parsedate_to_datetime(pd_).astimezone(TZ)
                    ts, date = int(t.timestamp()), t.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass
            desc = it.findtext("description") or ""
            summary = re.sub(r"<[^>]+>", " ", desc)
            summary = re.sub(r"\s+", " ", summary).strip()
            if summary.startswith(title[:20]):
                summary = ""
            items.append({"title": title, "source": src, "date": date, "url": (it.findtext("link") or "").strip(),
                          "summary": summary[:300], "ts": ts})
        items.sort(key=lambda x: -(x["ts"] or 0))
        return items
    return await cached(f"impl:gnews:{q}", 1800, fetch)


async def ex_dividend_calendar() -> list[dict] | None:
    async def fetch():
        out = []
        try:
            r = await _get("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL")
            for x in r.json():
                out.append({"code": x["Code"].strip(), "date": _roc_to_iso(x["Date"]), "kind": x.get("Exdividend", ""),
                            "cash": _num(x.get("CashDividend")), "stock": _num(x.get("StockDividendRatio"))})
        except Exception as e:
            print(f"[stock_impl] TWT48U: {e!r}")
        try:
            r = await _get("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost")
            for x in r.json():
                k = x.get("ExRrightsExDividend", "")
                out.append({"code": x["SecuritiesCompanyCode"].strip(), "date": _roc_to_iso(x["ExRrightsExDividendDate"]),
                            "kind": "權息" if "權" in k and "息" in k else ("權" if "權" in k else "息"),
                            "cash": _num(x.get("CashDividend")), "stock": _num(x.get("StockDividendRatio"))})
        except Exception as e:
            print(f"[stock_impl] tpex exright: {e!r}")
        return out or None
    return await cached("impl:exdiv_cal", 6 * 3600, fetch)


async def events(code: str) -> dict:
    m = await meta(code)
    name = m.get("name", "")
    news, cal = await asyncio.gather(google_news(f"{code} {name}".strip()), ex_dividend_calendar())
    today = dt.datetime.now(TZ).strftime("%Y-%m-%d")
    calendar = []
    for c in cal or []:
        if c["code"] != code or c["date"] < today:
            continue
        parts = []
        if c["cash"]:
            parts.append(f"配息 {c['cash']:.2f} 元")
        if c["stock"]:
            parts.append(f"配股率 {c['stock']:.4f}")
        calendar.append({"date": c["date"], "time": "", "kind": c["kind"] or "息",
                         "detail": "、".join(parts) or "除權息（金額待公告）"})
    calendar.sort(key=lambda x: x["date"])
    return {"code": code, "fetched_at": dt.datetime.now(TZ).strftime("%m/%d %H:%M"), "alerts": [],
            "calendar": calendar, "news": (news or [])[:30],
            "sources": {"news": "Google News RSS" if news is not None else "抓取失敗",
                        "calendar": "證交所 TWT48U／櫃買 exright_prepost" if cal is not None else "抓取失敗"}}


_BROKERS = ["大摩", "小摩", "摩根士丹利", "摩根大通", "高盛", "美銀", "花旗", "瑞銀", "野村", "麥格理", "里昂", "滙豐",
            "匯豐", "德意志", "巴克萊", "傑富瑞", "伯恩斯坦", "瑞穗", "大和", "FactSet", "凱基", "元大", "富邦", "國泰",
            "永豐", "群益", "統一", "兆豐", "第一金", "華南", "中信", "玉山", "康和", "宏遠", "台新"]


async def _all_names() -> frozenset[str]:
    """最新交易日全部上市櫃股名（目標價辨識排除他股用），快取 1 天。"""
    async def fetch():
        rows = await sql("SELECT DISTINCT name FROM price WHERE date = (SELECT max(date) FROM price) AND length(code) = 4")
        return sorted({r["name"].strip() for r in rows if r.get("name")})
    try:
        return frozenset(await cached("stock:all_names", 86400, fetch) or [])
    except Exception:
        return frozenset()


async def reports(code: str) -> dict:
    m = await meta(code)
    name = m.get("name", "")
    news = await google_news(f"{code} {name} 目標價".strip())
    from .events_impl import extract_target_price
    try:
        price = (await sql("SELECT close FROM price WHERE code=? AND close > 0 ORDER BY date DESC LIMIT 1", [code]) or [{}])[0].get("close")
    except Exception:
        price = None
    others_set = await _all_names()
    items, others = [], []
    for n in news or []:
        text = n["title"] + " " + n["summary"]
        tp = extract_target_price(text, price, name, code, others_set)
        broker = next((b for b in _BROKERS if b in text), "投顧" if "投顧" in text else "法人")
        row = {"title": n["title"], "source": n["source"], "date": n["date"][:10], "url": n["url"],
               "summary": n["summary"], "target_price": tp, "broker": broker}
        relevant = code in text or (name and name in text)
        (items if tp and relevant else others).append(row)
    return {"code": code, "name": name, "count": len(items), "items": items[:20], "others": others[:10],
            "cnyes_url": f"https://www.cnyes.com/twstock/{code}",
            "moneydj_url": f"https://www.moneydj.com/KMDJ/Report/ReportViewer.aspx?a={code}",
            "sources": {"news": "Google News RSS（目標價關鍵字；目標價以標題／摘要正則擷取）" if news is not None else "抓取失敗"}}


# ---------------------------------------------------------------- /api/stock-ptt
async def stock_ptt(code: str, days: int = 90) -> dict:
    url = f"https://www.ptt.cc/bbs/Stock/search?q={code}"
    m = await meta(code)

    async def fetch():
        posts = []
        for page in (1, 2):
            r = await _get("https://www.ptt.cc/bbs/Stock/search", params={"q": code, "page": page},
                           cookies={"over18": "1"})
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(r.text, "lxml")
            ents = soup.select("div.r-ent")
            for e in ents:
                a = e.select_one("div.title a")
                if not a:
                    continue
                href = a.get("href", "")
                mm = re.search(r"M\.(\d+)\.", href)
                date = dt.datetime.fromtimestamp(int(mm.group(1)), TZ).strftime("%Y-%m-%d") if mm else ""
                nrec = e.select_one("div.nrec")
                au = e.select_one("div.author")
                posts.append({"title": a.get_text(strip=True), "url": "https://www.ptt.cc" + href,
                              "push": nrec.get_text(strip=True) if nrec else "",
                              "author": au.get_text(strip=True) if au else "", "date": date})
            if len(ents) < 20:
                break
        return posts
    posts = await cached(f"impl:ptt:{code}", 1800, fetch)
    since = (dt.datetime.now(TZ) - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    res = [p for p in (posts or []) if p["date"] >= since]
    return {"code": code, "name": m.get("name", ""), "days": days, "search_url": url, "posts": res,
            "sources": {"ptt": "PTT Stock 板搜尋" if posts is not None else "抓取失敗"}}


# ---------------------------------------------------------------- /api/stock-brokers
def parse_moneydj(html: str) -> dict:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    buy, sell = [], []
    totals: dict[str, float | None] = {}
    date = ""
    mdate = re.search(r"最後更新日：(\d{4})/(\d{1,2})/(\d{1,2})", soup.get_text())
    if mdate:
        date = f"{mdate.group(1)}-{int(mdate.group(2)):02d}-{int(mdate.group(3)):02d}"
    for tr in soup.find_all("tr"):
        tds = [td.get_text(strip=True) for td in tr.find_all("td", recursive=False)]
        if len(tds) == 10 and _num(tds[1]) is not None and tds[4].endswith("%"):
            if tds[0]:
                buy.append({"broker": tds[0], "buy": _int(tds[1]), "sell": _int(tds[2]), "net": _int(tds[3]), "pct": tds[4]})
            if tds[5] and _num(tds[6]) is not None:
                sell.append({"broker": tds[5], "buy": _int(tds[6]), "sell": _int(tds[7]), "net": _int(tds[8]), "pct": tds[9]})
        elif len(tds) == 4 and tds[0] in ("合計買超張數", "平均買超成本"):
            totals[tds[0]] = _num(tds[1])
            totals[tds[2]] = _num(tds[3])
    bt, stt = totals.get("合計買超張數"), totals.get("合計賣超張數")
    return {"date": date, "buy_total": None if bt is None else int(bt), "sell_total": None if stt is None else int(stt),
            "net_diff": None if bt is None or stt is None else int(bt - stt),
            "buy_avg_cost": totals.get("平均買超成本"), "sell_avg_cost": totals.get("平均賣超成本"),
            "top_buy": buy[:15], "top_sell": sell[:15]}


async def brokers(code: str, period: str) -> dict:
    from .sources import moneydj
    url = ""

    async def fetch():
        nonlocal url
        r = await client().get(moneydj.MONEYDJ_BROKER.format(code=code, period=period),
                               headers={"User-Agent": BROWSER_UA})
        r.raise_for_status()
        html = r.content.decode("big5", "replace")
        return await run_in_threadpool(parse_moneydj, html)
    from .config import MONEYDJ_BROKER
    url = MONEYDJ_BROKER.format(code=code, period=period)
    data = await cached(f"impl:mdj:{code}:{period}", 1800, fetch)
    base = {"code": code, "period": period, "period_label": f"近{period}日", "date": "", "source_url": url,
            "buy_total": None, "sell_total": None, "net_diff": None, "buy_avg_cost": None, "sell_avg_cost": None,
            "top_buy": [], "top_sell": []}
    if data:
        base.update(data)
    base["sources"] = {"brokers": "MoneyDJ 券商分點" if data else "抓取失敗"}
    return base


# ---------------------------------------------------------------- /api/stock-dividends 填息
async def dividends(code: str) -> dict:
    from .sources import yahoo
    m = await meta(code)
    sym = yahoo.tw_symbol(code, m.get("market", "TWSE"))

    async def fetch():
        payload = await yahoo.chart(sym, interval="1d", rng="5y", events="div")
        divs = payload["chart"]["result"][0].get("events", {}).get("dividends", {}) or {}
        return [{"ex_date": dt.datetime.fromtimestamp(v["date"], TZ).strftime("%Y-%m-%d"),
                 "cash_div": round(v["amount"], 4)} for v in sorted(divs.values(), key=lambda x: -x["date"])]
    evs = await cached(f"impl:div:{sym}", 12 * 3600, fetch)
    rows = await sql("""SELECT strftime(CAST(date AS DATE), '%Y-%m-%d') AS d, close FROM price
                        WHERE code=? AND close IS NOT NULL ORDER BY date""", [code])
    ds = [r["d"] for r in rows]
    cs = [r["close"] for r in rows]
    import bisect
    events_out = []
    for e in evs or []:
        e = {**e, "pre_close": None, "yield_pct": None, "fill_days": None, "fill_date": None}
        i = bisect.bisect_left(ds, e["ex_date"])  # 除息日（或之後第一個交易日）
        if 0 < i < len(ds) and ds[0] < e["ex_date"]:
            pre = cs[i - 1]
            e["pre_close"] = pre
            e["yield_pct"] = round(e["cash_div"] / pre * 100, 2) if pre else None
            for k in range(i, len(ds)):
                if cs[k] >= pre:
                    e["fill_days"], e["fill_date"] = k - i + 1, ds[k]
                    break
        events_out.append(e)
    judged = [e for e in events_out if e["pre_close"] is not None]
    filled = [e for e in judged if e["fill_days"] is not None]
    return {"code": code, "symbol": sym, "events": events_out,
            "fill_rate": round(len(filled) / len(judged) * 100, 1) if judged else None,
            "avg_fill_days": round(sum(e["fill_days"] for e in filled) / len(filled), 1) if filled else None,
            "sources": {"dividends": "Yahoo Finance" if evs is not None else "抓取失敗",
                        "fill": "以 datalake 日收盤計算（僅近一年內除息可判斷）"}}


# ---------------------------------------------------------------- ETF
_REPO_DATA = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "constituents"))


def _local_holdings(code: str) -> dict | None:
    p = os.path.join(_REPO_DATA, f"{code}_latest.csv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    date = ""
    jp = os.path.join(_REPO_DATA, f"{code}_latest.json")
    if os.path.exists(jp):
        with open(jp, encoding="utf-8") as f:
            date = json.load(f).get("date", "")
    return {"date": date, "rows": [{"code": r["code"], "name": r["name"]} for r in rows]}


async def etf_full_holdings(code: str) -> dict | None:
    """完整持股（含權重／股數）：盤後 dashboard/etf_weights.json → 即時 MoneyDJ。回 etf_holdings_src 格式＋_src。"""
    from . import etf_holdings_src as hs
    st = _st()
    pre = st.precomputed("etf_weights") if hasattr(st, "precomputed") else None
    if pre and code in pre:
        return {**pre[code], "_src": "盤後預算 dashboard/etf_weights.json（MoneyDJ 基金持股）"}

    async def fetch():
        return await hs.fetch_async(code, client())
    h = await cached(f"impl:etf_full:{code}", 6 * 3600, fetch)
    return {**h, "_src": "MoneyDJ 基金持股（即時抓取）"} if h else None


async def etf_holdings(code: str) -> dict:
    full = await etf_full_holdings(code)
    if full:
        holdings = [{"code": r["code"], "name": r["name"], "market": r["market"], "is_tw": True,
                     "weight": r["weight"], "lots": r["lots"], "shares": r["shares"]} for r in full["rows"]]
        holdings.sort(key=lambda r: -(r["weight"] or 0))
        return {"code": code, "date": full.get("date", ""), "count": len(holdings), "holdings": holdings,
                "sources": {"holdings": full["_src"] + "；僅列台股，海外／期貨／現金部位略過"}}
    st = _st()
    src = None
    pre = st.precomputed("etf_holdings") if hasattr(st, "precomputed") else None
    if pre and code in pre:
        src, h = "盤後預算 dashboard/etf_holdings.json（來源 data/constituents）", pre[code]
    else:
        h = await run_in_threadpool(_local_holdings, code)
        if h:
            src = "repo data/constituents"
    holdings = []
    if h:
        codes = [r["code"] for r in h["rows"]]
        mk = {}
        if codes:
            ph = ",".join("?" * len(codes))
            for r in await sql(f"SELECT DISTINCT code, market FROM price WHERE code IN ({ph})", codes):
                mk[r["code"]] = "TPEX" if r["market"] == "TPEx" else r["market"]
        for r in h["rows"]:
            holdings.append({"code": r["code"], "name": r["name"], "market": mk.get(r["code"], "TWSE"),
                             "is_tw": True, "weight": None, "lots": None, "shares": None})
    return {"code": code, "date": (h or {}).get("date", ""), "count": len(holdings), "holdings": holdings,
            "sources": {"holdings": (src + "；MoneyDJ 抓取失敗，權重／股數未收錄") if src
                        else "此 ETF 無免費成分股資料來源（MoneyDJ 抓取失敗）"}}


async def active_etf(code: str, force: bool = False) -> dict:
    """主動式 ETF 每日持股昨今比對。優先讀盤後 dashboard/active_etf_{code}.json；沒有則即時抓今日持股、比對留空。"""
    from . import etf_holdings_src as hs
    st = _st()
    res = st.precomputed(f"active_etf_{code}") if hasattr(st, "precomputed") else None
    sources = {}
    if res:
        sources["holdings"] = "盤後預算 dashboard/active_etf_%s.json（MoneyDJ 基金持股，昨今快照比對）" % code
    else:
        async def fetch():
            return await hs.fetch_async(code, client())
        snap = await cached(f"impl:etf_full:{code}", 6 * 3600, fetch, force)
        if snap:
            res = {**hs.diff(snap, None), "name": snap.get("name", "")}
            sources["holdings"] = "MoneyDJ 基金持股（即時抓取）；尚無前日快照，昨今比對欄位留空"
        else:
            res = {"date": "", "prev_date": "", "has_diff": False, "added": [], "reduced": [], "holdings": [],
                   "name": ""}
            sources["holdings"] = "MoneyDJ 持股抓取失敗"
    nav = await etf_nav(code)
    all_aum = {}
    for c in hs.ACTIVE_ETFS:
        n = nav if c == code else await etf_nav(c)
        if n.get("aum_b"):
            all_aum[c] = n["aum_b"]
    sources["nav"] = (nav.get("sources") or {}).get("nav", "")
    return {"code": code, "name": res.get("name") or nav.get("name", ""), "date": res.get("date", ""),
            "prev_date": res.get("prev_date", ""), "has_diff": bool(res.get("has_diff")),
            "added": res.get("added", []), "reduced": res.get("reduced", []), "holdings": res.get("holdings", []),
            "nav": nav, "all_aum": all_aum, "sources": sources}


async def etf_nav(code: str) -> dict:
    async def fetch():
        r = await _get("https://mis.twse.com.tw/stock/data/all_etf.txt",
                       headers={"Referer": "https://mis.twse.com.tw/stock/etf_nav.jsp"})
        out = {}
        for blk in r.json().get("a1", []):
            for x in blk.get("msgArray", []) or []:
                out[x.get("a")] = x
        return out or None
    allx = await cached("impl:etfnav", 600, fetch)
    m = await meta(code)
    x = (allx or {}).get(code)
    base = {"available": False, "code": code, "name": m.get("name", ""), "price": None, "nav": None,
            "premium_pct": None, "prev_nav": None, "aum_b": None, "date": "", "time": "", "prev_price": None,
            "price_change": None, "price_pct": None}
    if not x:
        base["sources"] = {"nav": "證交所 MIS 無此 ETF 預估淨值" if allx else "抓取失敗"}
        return base
    price, nav = _num(x.get("e")), _num(x.get("f"))
    d = str(x.get("i", ""))
    iso = f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d) == 8 else ""
    prev = await sql("""SELECT close FROM price WHERE code=? AND close IS NOT NULL AND date < CAST(? AS DATE)
                        ORDER BY date DESC LIMIT 1""", [code, iso or "2999-01-01"])
    pp = prev[0]["close"] if prev else None
    units = _num(x.get("c"))
    base.update({"available": price is not None, "name": m.get("name") or x.get("b", ""), "price": price, "nav": nav,
                 "premium_pct": _num(x.get("g")), "prev_nav": _num(x.get("h")),
                 "aum_b": round(units * nav / 1e8, 1) if units and nav else None,
                 "date": iso, "time": x.get("j", ""), "prev_price": pp,
                 "price_change": None if price is None or pp is None else round(price - pp, 2),
                 "price_pct": None if price is None or not pp else round((price - pp) / pp * 100, 2),
                 "sources": {"nav": "證交所 MIS all_etf.txt（盤中預估淨值）"}})
    return base


# ---------------------------------------------------------------- 集保大戶（週）
async def tdcc_weeks(code: str) -> tuple[list[dict], str]:
    """回 (週別大戶持股陣列（舊→新）, 來源說明)。集保 OpenData 1-5 只提供最新一週，故至多一筆。"""
    td = await tdcc_all()
    if td is None:
        return [], "集保 OpenData 1-5 抓取失敗"
    if code not in td:
        return [], "集保 OpenData 1-5 無此代號"
    return [_tdcc_summary(td[code])], "集保 OpenData 1-5（僅提供最新一週，歷史週別未收錄）"


# ---------------------------------------------------------------- 自選股批次
async def mis_quotes(items: list[tuple[str, str]]) -> dict[str, dict]:
    """證交所 MIS 即時報價。items=[(code, 'TWSE'|'TPEX')]；回 {code: {price, prev_close, change, change_pct, time}}。"""
    from .config import TWSE_MIS
    out: dict[str, dict] = {}
    for i in range(0, len(items), 50):
        chunk = items[i:i + 50]
        ex = "|".join(f"{'otc' if m == 'TPEX' else 'tse'}_{c}.tw" for c, m in chunk)

        async def fetch(ex=ex):
            r = await _get(TWSE_MIS, params={"ex_ch": ex, "json": "1", "delay": "0"},
                           headers={"Referer": "https://mis.twse.com.tw/stock/index.jsp"})
            return r.json().get("msgArray") or []
        arr = await cached(f"impl:mis:{ex}", 20, fetch) or []
        for x in arr:
            price, prev = _num(x.get("z")), _num(x.get("y"))
            if price is None:  # 尚無成交：用最佳買價
                price = _num(str(x.get("b", "")).split("_")[0])
            out[x.get("c", "")] = {
                "price": price, "prev_close": prev,
                "change": None if price is None or prev is None else round(price - prev, 2),
                "change_pct": None if price is None or not prev else round((price - prev) / prev * 100, 2),
                "quote_time": x.get("t", ""), "mis_name": x.get("n", "")}
    return out


async def watchlist(codes: list[str]) -> dict:
    codes = [c for c in dict.fromkeys(c.strip().upper() for c in codes) if c][:100]
    if not codes:
        return {"items": [], "partial": False, "sources": {"TWSE_insti": "證交所", "TPEX_insti": "櫃買"}}
    ph = ",".join("?" * len(codes))
    rows = await sql(f"""SELECT p.code, p.name, p.market, strftime(CAST(p.date AS DATE), '%Y-%m-%d') AS d, p.close,
                i.foreign_net, i.trust_net, i.dealer_net, i.total_net,
                row_number() OVER (PARTITION BY p.code ORDER BY p.date DESC) AS rn
            FROM price p LEFT JOIN insti i ON i.code=p.code AND i.date=p.date
            WHERE p.code IN ({ph}) QUALIFY rn = 1""", codes)
    by = {r["code"]: r for r in rows}
    partial = not rows and hasattr(_st(), "sql")
    quotes = await mis_quotes([(c, "TPEX" if by[c]["market"] == "TPEx" else "TWSE") for c in codes if c in by])
    lots = lambda v: None if v is None else round(v / 1000)  # noqa: E731
    items = []
    for c in codes:
        r = by.get(c)
        if not r:
            items.append({"code": c, "name": "", "market": "", "market_label": "", "found": False, "alert": "",
                          "foreign_lots": None, "trust_lots": None, "dealer_lots": None, "total_lots": None,
                          "insti_date": ""})
            continue
        mk = "TPEX" if r["market"] == "TPEx" else r["market"]
        q = quotes.get(c, {})
        items.append({"code": c, "name": r["name"], "market": mk, "market_label": "上櫃" if mk == "TPEX" else "上市",
                      "found": True, "alert": "",
                      "foreign_lots": lots(r["foreign_net"]), "trust_lots": lots(r["trust_net"]),
                      "dealer_lots": lots(r["dealer_net"]), "total_lots": lots(r["total_net"]),
                      "insti_date": r["d"] if r["total_net"] is not None else "",
                      "close": r["close"], "price": q.get("price") if q.get("price") is not None else r["close"],
                      "prev_close": q.get("prev_close"), "change": q.get("change"),
                      "change_pct": q.get("change_pct"), "quote_time": q.get("quote_time", "")})
    return {"items": items, "partial": partial,
            "sources": {"TWSE_insti": "證交所", "TPEX_insti": "櫃買",
                        "insti": "tw-stock-datalake recent.parquet（最近一個有資料的交易日）",
                        "quote": "證交所 MIS getStockInfo" if quotes else "證交所 MIS 抓取失敗，price 改用最近收盤"}}
