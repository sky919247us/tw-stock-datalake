"""大盤相關端點。global / live-quotes / realtime 已可實際運作，其餘為待接 DB 的骨架。"""
import asyncio
from fastapi import APIRouter, Query, HTTPException
from ..sources import yahoo, twse
from ..db import store

router = APIRouter()


def _fmt_date(d: str | None) -> str | None:
    """MIS 回 20261201，原站前端吃 2026-12-01。"""
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if d and len(d) == 8 else d


@router.get("/global")
async def api_global(force_refresh: int = 0):
    cached = None if force_refresh else store.cache_get("global")
    if cached:
        return cached

    async def one(sym: str, label: str):
        try:
            q = yahoo.parse_quote(await yahoo.chart(sym, interval="5m", rng="1d"))
            if not q.get("spark"):  # 週末／休市時 range=1d 沒有分時：改取最近一個交易時段
                q2 = yahoo.parse_quote(await yahoo.chart(sym, interval="15m", rng="5d"), last_session=True)
                q["spark"], q["spark_ts"] = q2["spark"], q2["spark_ts"]
        except Exception:
            return {"symbol": sym, "label": label, "available": False}
        q["label"] = label
        return q

    items = await asyncio.gather(*[one(s, l) for s, l in yahoo.GLOBAL_TICKERS])
    out = {"items": list(items)}
    store.cache_set("global", out, 60)
    return out


@router.get("/live-quotes")
async def live_quotes(items: str = Query(..., description="逗號分隔股票代號")):
    codes = [c.strip() for c in items.split(",") if c.strip()][:50]
    data = await twse.mis_quotes([f"tse_{c}.tw" for c in codes])
    quotes = {}
    for m in data.get("msgArray", []):
        try:
            price = float(m.get("z") or m.get("pz") or 0) or None
            prev = float(m.get("y") or 0) or None
            quotes[m["c"]] = {
                "close": price,
                "prev": prev,
                "change": None if not (price and prev) else round(price - prev, 2),
                "pct": None if not (price and prev) else round((price - prev) / prev * 100, 2),
                "limit_up": float(m["u"]) if m.get("u") else None,
                "limit_down": float(m["w"]) if m.get("w") else None,
                "date": _fmt_date(m.get("d")),
            }
        except (TypeError, ValueError, KeyError):
            continue
    return {"time": data.get("queryTime", {}).get("sysTime", ""), "quotes": quotes,
            "sources": {"quotes": "證交所盤中即時系統"}}


@router.get("/realtime")
async def realtime():
    data = await twse.mis_quotes(["tse_t00.tw", "otc_o00.tw"])
    out: dict = {}
    for m in data.get("msgArray", []):
        key = "taiex" if m.get("ch", "").startswith("t00") else "tpex"
        price = float(m.get("z") or 0) or None
        prev = float(m.get("y") or 0) or None
        out[key] = {
            "available": price is not None, "code": m.get("c"), "name": m.get("n"),
            "price": price, "prev": prev,
            "open": float(m["o"]) if m.get("o") else None,
            "high": float(m["h"]) if m.get("h") else None,
            "low": float(m["l"]) if m.get("l") else None,
            "change": None if not (price and prev) else round(price - prev, 2),
            "pct": None if not (price and prev) else round((price - prev) / prev * 100, 2),
            "time": (m.get("t") or "")[:5], "date": _fmt_date(m.get("d")), "bids": [], "asks": [],
        }
    return out


# ---- 以下需接你的 DB，形狀見 api-samples/ ----------------------------------
def _todo(name: str):
    raise HTTPException(501, f"{name}: 待接資料庫。回應格式見 api-samples/{name}.json")


@router.get("/market")
async def market(market: str = "TWSE", date: str = "latest", refresh: str = ""):
    from .. import market_impl
    return await market_impl.market(date, force=refresh in ("1", "true"))


async def _hist(kind: str, market: str, days: int) -> dict:
    from starlette.concurrency import run_in_threadpool
    from .. import market_impl
    pre = getattr(store, "precomputed", None)
    data = await run_in_threadpool(pre, f"market_{kind}_{market}") if pre else None
    if data and data.get("days"):
        rows, src = data["days"], f"盤後彙整 {data.get('updated', '')}".strip()
    else:
        rows, src = await market_impl.live_history(kind, market), "即時抓取近幾日（盤後彙整檔不存在）"
    rows = rows[-max(1, days):] if days > 0 else rows
    return {"market": market, "count": len(rows), "days": rows, "sources": {"history": src}}


@router.get("/market-insti-history")
async def insti_history(market: str = Query("twse", pattern="^(twse|tpex)$"), days: int = 60):
    return await _hist("insti", market, days)


@router.get("/market-margin-history")
async def margin_history(market: str = Query("twse", pattern="^(twse|tpex)$"), days: int = 60):
    return await _hist("margin", market, days)


@router.get("/market-futures-history")
async def futures_history(days: int = 60):
    from .. import tabs_impl
    return await tabs_impl.futures_history(days)


@router.get("/rankings")
async def rankings(market: str = Query("twse", pattern="^(twse|tpex)$"), kind: str = "insti", days: int = 1,
                   limit: int = 30, include_etf: str = "true", date: str = "", refresh: str = ""):
    from starlette.concurrency import run_in_threadpool
    from .. import analytics, market_impl, stock_impl
    top = max(1, min(limit, 100))
    etf = include_etf.lower() not in ("false", "0")
    q = market_impl._ymd(date) if date and date != "latest" else ""
    force = refresh in ("1", "true")
    key = f"rankings:{market}:{q}:{top}:{etf}"
    hit = None if force else store.cache_get(key)
    if hit is not None:
        return hit
    mk = "TWSE" if market == "twse" else "TPEX"
    sources: dict[str, str] = {}
    insti_err = margin_err = ""
    insti_date = None
    ranks: dict = {}
    # ---- 法人
    if market == "twse":
        data = None
        if not q and hasattr(store, "precomputed"):
            data = await run_in_threadpool(store.precomputed, "rankings_twse")
        if not data and hasattr(store, "sql"):
            try:
                data = await run_in_threadpool(analytics.rankings, store, "twse", 100, market_impl._iso(q) if q else None)
            except Exception as e:  # noqa: BLE001
                print(f"[rankings] twse insti 失敗: {e!r}")
        if data and data.get("insti_rankings"):
            insti_date = data.get("insti_date")
            for k, v in data["insti_rankings"].items():
                f = lambda rs: [r for r in rs if etf or not str(r.get("code", "")).startswith("00")][:top]  # noqa: E731
                ranks[k] = {"buy": f(v.get("buy", [])), "sell": f(v.get("sell", []))}
            sources["TWSE_insti"] = f"證交所 三大法人買賣超（tw-stock-datalake {insti_date}）"
        else:
            insti_err, sources["TWSE_insti"] = "查無上市法人資料", "無資料"
    else:
        rows = None
        for d in market_impl.weekdays_back(q, 8):
            rows = await market_impl.tpex_insti_stocks(d)
            if rows:
                break
        if rows:
            insti_date = rows[0]["date"]
            ranks = market_impl.insti_rank([r for r in rows if etf or not r["code"].startswith("00")], top)
            sources["TPEX_insti"] = f"櫃買中心 三大法人買賣明細 {insti_date}"
        else:
            insti_err, sources["TPEX_insti"] = "櫃買中心三大法人資料抓取失敗", "抓取失敗"
    # ---- 融資
    allm = None
    if q:
        for d in market_impl.weekdays_back(q, 6):
            allm = await (stock_impl.cached(f"impl:twse_margin:{d}", 1800, lambda d=d: stock_impl._twse_margin_day(d))
                          if market == "twse" else market_impl.tpex_margin_day_stocks(d))
            if allm:
                break
    else:
        allm = await (stock_impl.twse_margin_all() if market == "twse" else stock_impl.tpex_margin_all())
    inc, dec, mdate = market_impl.margin_rank(allm, top, etf)
    if allm:
        sources[f"{mk}_margin"] = ("證交所 MI_MARGN" if market == "twse" else "櫃買中心 融資融券餘額") + f" {mdate or ''}"
    else:
        margin_err, sources[f"{mk}_margin"] = "融資融券資料抓取失敗", "抓取失敗"
    out = {"market": market, "insti_date": insti_date, "margin_date": mdate,
           "insti_rankings": ranks,
           "top_insti_buy": ranks.get("foreign", {}).get("buy", []),
           "top_insti_sell": ranks.get("foreign", {}).get("sell", []),
           "margin_rankings": {"inc": inc, "dec": dec},
           "top_margin_inc": inc, "top_margin_dec": dec,
           "insti_error": insti_err, "margin_error": margin_err,
           "sources": sources, "fallback": False}
    store.cache_set(key, out, 1800 if not (insti_err or margin_err) else 120)
    return out


@router.get("/pulse")
async def pulse(force_refresh: int = 0, refresh: str = ""):
    from .. import home_impl
    return await home_impl.pulse(bool(force_refresh or refresh))


@router.get("/futures")
async def futures(date: str = "", force_refresh: int = 0):
    from .. import tabs_impl
    return await tabs_impl.futures(date, bool(force_refresh))


@router.get("/subsectors")
async def subsectors(force_refresh: int = 0):
    from .. import tabs_impl
    return await tabs_impl.subsectors(bool(force_refresh))


@router.get("/sector-stocks/{name}")
async def sector_stocks(name: str):
    from .. import tabs_impl
    return await tabs_impl.sector_stocks(name)


@router.get("/us-heatmap")
async def us_heatmap(force_refresh: int = 0, refresh: str = ""):
    from .. import tabs_impl
    return await tabs_impl.us_heatmap(bool(force_refresh) or refresh in ("1", "true"))


@router.get("/intraday-radar")
async def intraday_radar(force_refresh: int = 0, refresh: str = ""):
    from .. import tabs_impl
    return await tabs_impl.intraday_radar(bool(force_refresh) or refresh in ("1", "true"))
