"""個股端點。kline / intraday 直接轉打 Yahoo，與原站一致。"""
from fastapi import APIRouter, Query, HTTPException
from ..sources import yahoo, moneydj
from ..db import store

router = APIRouter()


def _todo(name: str):
    raise HTTPException(501, f"{name}: 待接資料庫。回應格式見 api-samples/{name}.json")


@router.get("/kline/{code}")
async def kline(
    code: str,
    interval: str = Query("1d", pattern="^(1d|1wk|1mo)$"),
    range: str = Query("6mo", pattern="^(3mo|6mo|1y|2y|5y|10y|max)$"),
):
    payload = await yahoo.chart(yahoo.tw_symbol(code), interval=interval, rng=range)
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
    sym = yahoo.tw_symbol(code)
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
    sym = yahoo.tw_symbol(code)
    payload = await yahoo.chart(sym, interval="1d", rng="5y", events="div")
    divs = payload["chart"]["result"][0].get("events", {}).get("dividends", {}) or {}
    import datetime as dt
    events = [
        {"ex_date": dt.datetime.utcfromtimestamp(v["date"]).strftime("%Y-%m-%d"), "cash_div": round(v["amount"], 4)}
        for v in sorted(divs.values(), key=lambda x: -x["date"])
    ]
    # 填息天數需比對日線收盤，接 DB 後於此補上 pre_close / yield_pct / fill_days / fill_date
    return {"code": code, "symbol": sym, "events": events}


@router.get("/stock-brokers/{code}")
async def brokers(code: str, period: str = Query("1", pattern="^(1|5|20)$")):
    html, url = await moneydj.brokers(code, period)
    # TODO: 以 BeautifulSoup 解析 zco 表格，欄位見 api-samples/brokers.json
    return {"code": code, "period": period, "source_url": url, "top_buy": [], "top_sell": []}


@router.get("/stock-chips-history/{code}")
async def chips_history(code: str, days: int = 20):
    from starlette.concurrency import run_in_threadpool
    rows = await run_in_threadpool(store.daily_chips, code, days)
    meta = await run_in_threadpool(store.stock_meta, code) if hasattr(store, "stock_meta") else None
    mk = (meta or {}).get("market")
    return {"code": code, "market": "TPEX" if mk == "TPEx" else mk, "count": len(rows), "days": rows,
            "sources": ["三大法人買賣超、收盤價（tw-stock-datalake）；融資券、當沖尚未收錄"]}


@router.get("/stock/{code}")
async def stock(code: str, date: str = ""):
    _todo("stock")


@router.get("/stock-extra/{code}")
async def stock_extra(code: str):
    _todo("extra")


@router.get("/stock-fundamentals/{code}")
async def fundamentals(code: str, force_refresh: int = 0):
    _todo("fund")


@router.get("/stock-pe-history/{code}")
async def pe_history(code: str):
    _todo("pehist")


@router.get("/stock-events/{code}")
async def events(code: str):
    _todo("events")


@router.get("/stock-reports/{code}")
async def reports(code: str):
    _todo("reports")


@router.get("/stock-ptt/{code}")
async def stock_ptt(code: str, days: int = 90):
    _todo("stockptt")


@router.get("/etf-holdings/{code}")
async def etf_holdings(code: str, force_refresh: int = 0):
    _todo("etfhold")


@router.get("/etf-nav/{code}")
async def etf_nav(code: str):
    _todo("etfnav")


@router.get("/active-etf/{code}")
async def active_etf(code: str, force_refresh: int = 0):
    _todo("activeetf")
