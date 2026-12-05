"""Yahoo Finance —— 國際指標、K 線、分時、配息。免費、免金鑰。"""
from ..config import YAHOO_CHART
from .http import get_json

# 首頁跑馬燈用的 symbol 對照（照抄原站 21 格）
GLOBAL_TICKERS: list[tuple[str, str]] = [
    ("NQ=F", "那斯達克期貨(延10)"),
    ("ES=F", "S&P 500 期貨(延10)"),
    ("YM=F", "道瓊期貨(延10)"),
    ("^N225", "日經(延15)"),
    ("^KS11", "韓股(延20)"),
    ("^HSI", "恆生(延15)"),
    ("TSM", "台積電 ADR"),
    ("^SOX", "費城半導體"),
    ("^IXIC", "那斯達克"),
    ("TWD=X", "美元／台幣"),
    ("^VIX", "VIX 恐慌"),
    ("GC=F", "黃金期貨(延10)"),
    ("BTC-USD", "比特幣 BTC"),
    ("CL=F", "WTI 原油(延10)"),
    ("BZ=F", "布蘭特原油(延10)"),
    ("^FVX", "美債5年利率"),
    ("^TNX", "美債10年利率"),
    ("^TYX", "美債30年利率"),
]


async def chart(symbol: str, interval: str = "1d", rng: str = "6mo", events: str = ""):
    params = {"interval": interval, "range": rng}
    if events:
        params["events"] = events
    return await get_json(YAHOO_CHART.format(symbol=symbol), params=params)


def parse_quote(payload: dict) -> dict:
    """把 Yahoo chart 回應轉成前端 /api/global items[] 的格式。"""
    res = payload["chart"]["result"][0]
    meta = res["meta"]
    closes = [c for c in (res.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c is not None]
    price = meta.get("regularMarketPrice")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    return {
        "symbol": meta.get("symbol"),
        "available": price is not None,
        "price": price,
        "prev": prev,
        "change": None if price is None or prev is None else round(price - prev, 4),
        "change_pct": None if not prev else round((price - prev) / prev * 100, 2),
        "spark": closes[-48:],
    }


def tw_symbol(code: str, market: str = "TWSE") -> str:
    """2330 -> 2330.TW ／ 上櫃 -> .TWO"""
    return f"{code}.{'TWO' if market.upper() == 'TPEX' else 'TW'}"
