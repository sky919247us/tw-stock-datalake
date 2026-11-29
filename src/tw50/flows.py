"""被動資金買賣盤估算。
- 刪除股：ETF 目前持有股數即為需賣出股數（精確）。
- 納入股：以現有成分股的「ETF 持股 ÷ 發行股數」比例（反映 ETF 規模 × 自由流通係數）
  的中位數與四分位距，乘上新成分股發行股數，估計需買進股數。
- 與近 20 個交易日平均成交量比較，算出「相當於幾天的成交量」。
追蹤同一指數的 ETF 一起計算：富時臺灣50 → 0050 + 006208；特選臺灣TOP50 → 009816。"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from .event_study import stock_month
from .fetch import fetch_company_basic
from .holdings import fetch as fetch_holdings

TRACKERS = {"0050": ["0050", "006208"], "009816": ["009816"]}


def avg_volume(code: str, today: dt.date, n: int = 20) -> float:
    frames = []
    d = today.replace(day=1)
    for _ in range(2):
        try:
            frames.append(stock_month_vol(code, d.year, d.month))
        except Exception:
            pass
        d = (d - dt.timedelta(days=1)).replace(day=1)
    if not frames:
        return float("nan")
    v = pd.concat(frames).sort_values("date")
    return float(v.volume.tail(n).mean())


def stock_month_vol(code, y, m) -> pd.DataFrame:
    import json
    from .event_study import RAW, _roc, _f
    stock_month(code, y, m)  # 確保快取存在
    d = json.loads((RAW / f"{code}_{y}{m:02d}.json").read_text(encoding="utf-8"))
    return pd.DataFrame([{"date": _roc(r[0]), "volume": _f(r[1])} for r in d.get("data", [])])


def estimate(index: str, adds: list[str], deletes: list[str], prices: dict[str, float], today: dt.date) -> dict:
    basic = fetch_company_basic()
    shares_out = dict(zip(basic.code, basic.shares))
    held = {}
    ratios = []
    for etf in TRACKERS[index]:
        _, h = fetch_holdings(etf)
        for _, r in h.iterrows():
            held[r.code] = held.get(r.code, 0) + r.held
    for c, q in held.items():
        if shares_out.get(c):
            ratios.append(q / shares_out[c])
    rs = pd.Series(ratios)
    r25, r50, r75 = rs.quantile(0.25), rs.median(), rs.quantile(0.75)
    rows = []
    for c in adds:
        so = shares_out.get(c, float("nan"))
        vol = avg_volume(c, today)
        mid = r50 * so
        rows.append({"code": c, "side": "buy", "shares": mid, "low": r25 * so, "high": r75 * so,
                     "amount": mid * prices.get(c, float("nan")), "avg_vol20": vol, "days": mid / vol if vol else None})
    for c in deletes:
        q = held.get(c, float("nan"))
        vol = avg_volume(c, today)
        rows.append({"code": c, "side": "sell", "shares": q, "low": q, "high": q,
                     "amount": q * prices.get(c, float("nan")), "avg_vol20": vol, "days": q / vol if vol else None})
    return {"etfs": TRACKERS[index], "ownership_median": float(r50), "rows": rows}
