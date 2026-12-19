"""個股端點。kline / intraday 直接轉打 Yahoo，與原站一致。"""
import re

from fastapi import APIRouter, Query, HTTPException
from ..sources import yahoo, moneydj
from ..db import store
from .. import stock_impl as impl

router = APIRouter()


def _todo(name: str):
    raise HTTPException(501, f"{name}: 待接資料庫。回應格式見 api-samples/{name}.json")


async def _sym(code: str) -> str:
    """依上市／上櫃決定 Yahoo 代號（上櫃為 .TWO）。"""
    try:
        m = await impl.meta(code) or {}
    except Exception:
        m = {}
    return yahoo.tw_symbol(code, m.get("market") or "TWSE")


@router.get("/kline/{code}")
async def kline(
    code: str,
    interval: str = Query("1d", pattern="^(1d|1wk|1mo)$"),
    range: str = Query("6mo", pattern="^(3mo|6mo|1y|2y|5y|10y|max)$"),
):
    payload = await yahoo.chart(await _sym(code), interval=interval, rng=range)
    res = payload["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    ts = res.get("timestamp") or []
    candles = [
        {"t": t, "o": q["open"][i], "h": q["high"][i], "l": q["low"][i],
         "c": q["close"][i], "v": q["volume"][i]}
        for i, t in enumerate(ts) if q["close"][i] is not None
    ]
    return {"code": code, "interval": interval, "range": range, "candles": candles}


@router.get("/intraday/{code}")
async def intraday(code: str):
    sym = await _sym(code)
    payload = await yahoo.chart(sym, interval="1m", rng="1d")
    res = payload["chart"]["result"][0]
    meta, q = res["meta"], res["indicators"]["quote"][0]
    ts = res.get("timestamp") or []
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=8))
    points = []
    for i, t in enumerate(ts):
        p = q["close"][i]
        if p is None:
            continue
        lt = dt.datetime.fromtimestamp(t, tz)
        points.append({"t": lt.strftime("%H:%M"), "m": len(points) + 1, "p": p,
                       "v": round((q["volume"][i] or 0) / 1000)})  # 股 -> 張，與原站一致
    return {"code": code, "symbol": sym, "prev_close": meta.get("chartPreviousClose"),
            "high": meta.get("regularMarketDayHigh"), "low": meta.get("regularMarketDayLow"),
            "last": meta.get("regularMarketPrice"), "points": points}


@router.get("/stock-dividends/{code}")
async def dividends(code: str):
    return await impl.dividends(code)


@router.get("/stock-brokers/{code}")
async def brokers(code: str, period: str = Query("1", pattern="^(1|5|20)$")):
    return await impl.brokers(code, period)


@router.get("/stock-chips-history/{code}")
async def chips_history(code: str, days: int = 20):
    from starlette.concurrency import run_in_threadpool
    rows = await run_in_threadpool(store.daily_chips, code, days)
    meta = await run_in_threadpool(store.stock_meta, code) if hasattr(store, "stock_meta") else None
    mk = (meta or {}).get("market")
    tdcc, tdcc_src = await impl.tdcc_weeks(code.strip().upper())
    return {"code": code, "market": "TPEX" if mk == "TPEx" else mk, "count": len(rows), "days": rows,
            "tdcc": tdcc,
            "sources": ["三大法人買賣超、收盤價（tw-stock-datalake）；融資券、當沖尚未收錄", f"大戶持股：{tdcc_src}"]}


@router.get("/stock/{code}")
async def stock(code: str, date: str = ""):
    code = code.strip().upper()
    data = await impl.stock(code, date)
    if data is None:
        raise HTTPException(404, f"查無代號 {code} 的上市／上櫃資料")
    return data


@router.get("/stock-extra/{code}")
async def stock_extra(code: str):
    return await impl.stock_extra(code.strip().upper())


@router.get("/stock-fundamentals/{code}")
async def fundamentals(code: str, force_refresh: int = 0):
    return await impl.fundamentals(code.strip().upper(), bool(force_refresh))


@router.get("/stock-pe-history/{code}")
async def pe_history(code: str):
    return await impl.pe_history(code.strip().upper())


@router.get("/stock-events/{code}")
async def events(code: str):
    return await impl.events(code.strip().upper())


@router.get("/stock-reports/{code}")
async def reports(code: str):
    return await impl.reports(code.strip().upper())


@router.get("/stock-ptt/{code}")
async def stock_ptt(code: str, days: int = 90):
    return await impl.stock_ptt(code.strip().upper(), max(1, min(days, 365)))


@router.get("/etf-holdings/{code}")
async def etf_holdings(code: str, force_refresh: int = 0):
    return await impl.etf_holdings(code.strip().upper())


@router.get("/etf-nav/{code}")
async def etf_nav(code: str):
    return await impl.etf_nav(code.strip().upper())


@router.get("/active-etf/{code}")
async def active_etf(code: str, force_refresh: int = 0, refresh: str = ""):
    return await impl.active_etf(code.strip().upper(), bool(force_refresh) or refresh == "true")


# ---------------------------------------------------------------- ETF 總覽（盤後 precompute_etf.py 產出的 R2 JSON）
_ETF_CODE = re.compile(r"^[0-9]{4,6}[A-Z]?$")  # 0050、006208、00981A、00679B；擋掉路徑穿越與其他字元


async def _etf_precomputed(name: str, what: str):
    """讀 dashboard/<name>.json（快取 10 分鐘）；store 不支援盤後預算時回 503，檔案不存在回 404。"""
    from starlette.concurrency import run_in_threadpool
    st = impl._st()
    if not hasattr(st, "precomputed"):
        raise HTTPException(503, "ETF 總覽需要 datalake／R2 設定（盤後預算 JSON）")

    async def fetch():
        return await run_in_threadpool(st.precomputed, name)
    data = await impl.cached(f"etf_overview:{name}", 600, fetch)
    if data is None:
        raise HTTPException(404, f"查無 {what}（盤後預算尚未產生）")
    return data


@router.get("/etf/universe")
async def etf_universe():
    return await _etf_precomputed("etf/universe", "ETF 總覽清單")


@router.get("/etf/dividends")
async def etf_dividends():
    return await _etf_precomputed("etf/dividends", "ETF 配息事件")


@router.get("/etf/detail/{code}")
async def etf_detail(code: str):
    code = code.strip().upper()
    if not _ETF_CODE.match(code):
        raise HTTPException(400, "ETF 代號格式錯誤")
    return await _etf_precomputed(f"etf/detail/{code}", f"ETF {code} 明細")
