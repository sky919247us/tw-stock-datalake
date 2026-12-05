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
async def market(market: str = "TWSE", date: str = "latest"):
    _todo("market")


@router.get("/market-insti-history")
async def insti_history(market: str = Query("twse", pattern="^(twse|tpex)$"), days: int = 60):
    return {"market": market, "count": 0, "days": store.market_insti_history(market, days)}


@router.get("/market-margin-history")
async def margin_history(market: str = Query("twse", pattern="^(twse|tpex)$"), days: int = 60):
    return {"market": market, "count": 0, "days": store.market_margin_history(market, days)}


@router.get("/market-futures-history")
async def futures_history(days: int = 60):
    return {"count": 0, "days": store.market_futures_history(days)}


@router.get("/rankings")
async def rankings(market: str = Query("twse", pattern="^(twse|tpex)$"), kind: str = "insti", days: int = 1):
    if not hasattr(store, "sql"):
        _todo("rankings")
    from .. import analytics
    from starlette.concurrency import run_in_threadpool
    key = f"rankings:{market}"
    hit = store.cache_get(key)
    if hit is None:
        hit = (await run_in_threadpool(store.precomputed, f"rankings_{market}")
               or await run_in_threadpool(analytics.rankings, store, market))
        store.cache_set(key, hit, 1800)
    return hit


@router.get("/pulse")
async def pulse(force_refresh: int = 0, refresh: str = ""):
    from .. import home_impl
    return await home_impl.pulse(bool(force_refresh or refresh))


@router.get("/futures")
async def futures(date: str = ""):
    _todo("futures")


@router.get("/subsectors")
async def subsectors(force_refresh: int = 0):
    _todo("subsectors")


@router.get("/sector-stocks/{name}")
async def sector_stocks(name: str):
    _todo("sectorstocks")


@router.get("/us-heatmap")
async def us_heatmap(force_refresh: int = 0):
    _todo("usheat")


@router.get("/intraday-radar")
async def intraday_radar(force_refresh: int = 0):
    _todo("radar")
