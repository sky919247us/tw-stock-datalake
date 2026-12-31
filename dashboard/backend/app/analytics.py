"""以 datalake 全市場資料計算：法人排行、籌碼選股、技術選股。欄位比照 api-samples。"""
from __future__ import annotations

import math
from typing import Any

import pandas as pd

MKT = {"twse": "TWSE", "tpex": "TPEx"}


def _clean(v):
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def _rows(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def _limits(prev: float) -> tuple[float, float]:
    # 近似：±10%（未依升降單位進位）
    return round(prev * 1.1, 2), round(prev * 0.9, 2)


def _out_market(m: str) -> str:
    return "TPEX" if m == "TPEx" else m


# ---------------------------------------------------------------- 法人排行
def rankings(st, market: str, top: int = 30, date: str | None = None) -> dict[str, Any]:
    mk = MKT[market]
    if date:  # 指定日期：取該日（含）以前最近一個有資料的交易日
        d = st.sql("SELECT max(date) AS d FROM insti WHERE market=? AND date <= CAST(? AS DATE)", [mk, date])[0]["d"]
    else:
        d = st.sql("SELECT max(date) AS d FROM insti WHERE market=?", [mk])[0]["d"]
    df = pd.DataFrame(st.sql("""SELECT i.code, i.name, i.foreign_net, i.trust_net, i.dealer_net, i.total_net,  -- 股；前端 sharesToLots 自行換算
               p.close FROM insti i LEFT JOIN price p ON p.code=i.code AND p.date=i.date
            WHERE i.market=? AND i.date=?""", [mk, d]))
    out: dict[str, Any] = {}
    if not df.empty:
        df["market"] = _out_market(mk)
        df["market_label"] = "上市" if mk == "TWSE" else "上櫃"
        df["date"] = str(d)[:10]
        for key, col in (("total", "total_net"), ("foreign", "foreign_net"), ("trust", "trust_net"), ("dealer", "dealer_net")):
            s = df.dropna(subset=[col])
            out[key] = {"buy": _rows(s[s[col] > 0].nlargest(top, col)),
                        "sell": _rows(s[s[col] < 0].nsmallest(top, col))}
    return {"market": market, "insti_date": str(d)[:10] if d else None, "margin_date": None,
            "insti_rankings": out, "margin_rankings": None,
            "sources": ["證交所／櫃買中心 三大法人買賣超（tw-stock-datalake）", "融資融券：尚未收錄"]}


# ---------------------------------------------------------------- 籌碼選股
RULES = {"foreign_streak_days": 6, "trust_streak_days": 4, "streak_min_lots": 300,
         "first_lookback": 10, "min_today_lots": 100,
         "turn_sell_days": 3, "turn_sell_lots": 300}


def chip_screens(st, window: int = 21) -> dict[str, Any]:
    dates = st.recent_dates(window + 1)
    df = pd.DataFrame(st.sql("""SELECT strftime(CAST(i.date AS DATE), '%Y-%m-%d') AS date, i.market, i.code, i.name,
               round(i.foreign_net/1000) AS f, round(i.trust_net/1000) AS t, round(i.total_net/1000) AS tot,
               p.close FROM insti i LEFT JOIN price p ON p.code=i.code AND p.date=i.date
            WHERE i.date >= CAST(? AS DATE)""", [dates[0]]))
    if df.empty:
        return {"date": None, "history_days": {}, "rules": RULES, "streaks": [], "trust_first": [], "foreign_turn": []}
    last = df["date"].max()
    hist = {_out_market(m): int(g["date"].nunique()) for m, g in df.groupby("market")}
    streaks, firsts, turns = [], [], []
    all_dates = sorted(df["date"].unique())
    for code, g in df.sort_values("date").groupby("code"):
        # 補齊缺漏日（當天無法人資料列 = 淨額 0），避免連續天數灌水
        g = g.set_index("date").reindex(all_dates)
        g[["code", "name", "market"]] = g[["code", "name", "market"]].ffill().bfill()
        g[["f", "t", "tot"]] = g[["f", "t", "tot"]].fillna(0)
        g = g.reset_index().rename(columns={"index": "date"})
        cur = g.iloc[-1]
        if pd.isna(cur["close"]):
            continue
        prev = g.iloc[-2]["close"] if len(g) > 1 else None
        base = {"code": code, "name": cur["name"], "market": _out_market(cur["market"]), "date": last,
                "foreign_lots": _clean(cur["f"]), "trust_lots": _clean(cur["t"]), "total_lots": _clean(cur["tot"]),
                "close": _clean(cur["close"]), "prev": _clean(prev),
                "pct": round((cur["close"] / prev - 1) * 100, 2) if prev and cur["close"] else None}
        if prev:
            base["limit_up"], base["limit_down"] = _limits(prev)
        for who, col, need in (("foreign", "f", RULES["foreign_streak_days"]), ("trust", "t", RULES["trust_streak_days"])):
            vals = g[col].fillna(0).tolist()
            sign = 1 if vals[-1] > 0 else -1 if vals[-1] < 0 else 0
            if not sign:
                continue
            n = 0
            for v in reversed(vals):
                if (v > 0 and sign > 0) or (v < 0 and sign < 0):
                    n += 1
                else:
                    break
            cum = sum(vals[-n:])
            if n >= need and abs(cum) >= RULES["streak_min_lots"]:
                streaks.append({**base, "who": who, "side": "buy" if sign > 0 else "sell", "days": n,
                                "capped": n >= len(vals), "cum_lots": cum})
        t = g["t"].fillna(0).tolist()
        look = t[-(RULES["first_lookback"] + 1):-1]
        if t[-1] >= RULES["min_today_lots"] and len(look) == RULES["first_lookback"] and all(v <= 0 for v in look):
            firsts.append(base)
        # 外資轉買：今日買超，之前連賣 >= turn_sell_days 天、累計賣超 >= turn_sell_lots 張
        f = g["f"].fillna(0).tolist()
        if f[-1] >= RULES["min_today_lots"]:
            n = 0
            for v in reversed(f[:-1]):
                if v < 0:
                    n += 1
                else:
                    break
            sold = sum(f[-1 - n:-1]) if n else 0
            if n >= RULES["turn_sell_days"] and -sold >= RULES["turn_sell_lots"]:
                turns.append({**base, "sell_days": n, "sell_lots": int(sold), "capped": n >= len(f) - 1})
    streaks.sort(key=lambda x: -abs(x["cum_lots"]))
    firsts.sort(key=lambda x: -(x["trust_lots"] or 0))
    turns.sort(key=lambda x: -(x["foreign_lots"] or 0))
    return {"date": last, "history_days": hist, "rules": RULES, "streaks": streaks, "trust_first": firsts,
            "foreign_turn": turns,
            "sources": ["三大法人買賣超（tw-stock-datalake）"]}


# ---------------------------------------------------------------- 技術選股
def _kd(df: pd.DataFrame, n=9):
    low, high = df["low"].rolling(n).min(), df["high"].rolling(n).max()
    rsv = ((df["close"] - low) / (high - low).replace(0, float("nan")) * 100).astype(float).fillna(50)
    k = rsv.ewm(alpha=1 / 3, adjust=False).mean()
    d = k.ewm(alpha=1 / 3, adjust=False).mean()
    return k, d


def tech_screens(st, min_lots: int = 500, bias_th: float = 7.0, window: int = 80) -> dict[str, Any]:
    dates = st.recent_dates(window)
    df = pd.DataFrame(st.sql("""SELECT strftime(CAST(p.date AS DATE), '%Y-%m-%d') AS date, p.market, p.code, p.name,
               p.open, p.high, p.low, p.close, p.volume/1000 AS vol,
               round(i.foreign_net/1000) AS f, round(i.trust_net/1000) AS t
            FROM price p LEFT JOIN insti i ON i.code=p.code AND i.date=p.date
            WHERE p.date >= CAST(? AS DATE) AND p.close IS NOT NULL AND p.close > 0""", [dates[0]]))
    if df.empty:
        return {"date": None, "history_days": {}, "min_lots": min_lots, "bias_th": bias_th, "count": 0, "items": []}
    last = df["date"].max()
    hist = {_out_market(m): int(g["date"].nunique()) for m, g in df.groupby("market")}
    items = []
    for code, g in df.sort_values("date").groupby("code"):
        g = g.reset_index(drop=True)
        if g.iloc[-1]["date"] != last or len(g) < 21:
            continue
        c, v = g["close"], g["vol"]
        cur, prev = c.iloc[-1], c.iloc[-2]
        if v.iloc[-1] < min_lots:
            continue
        ma5, ma20, ma60 = c.rolling(5).mean(), c.rolling(20).mean(), c.rolling(60).mean()
        k, d = _kd(g)
        ema12, ema26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
        dif = ema12 - ema26
        macd = dif.ewm(span=9, adjust=False).mean()
        osc = dif - macd
        bias5 = (cur / ma5.iloc[-1] - 1) * 100
        flags = []
        hi20 = g["high"].iloc[-21:-1].max()
        lo20 = g["low"].iloc[-21:-1].min()
        if cur > hi20: flags.append("high20")
        if len(g) >= 61 and cur > g["high"].iloc[-61:-1].max(): flags.append("high60")
        if cur < lo20: flags.append("low20")
        if len(g) >= 61 and cur < g["low"].iloc[-61:-1].min(): flags.append("low60")
        if v.iloc[-1] >= 2 * v.iloc[-6:-1].mean(): flags.append("volx2")
        if bias5 >= bias_th: flags.append("bias5_up")
        if bias5 <= -bias_th: flags.append("bias5_down")
        if k.iloc[-2] <= d.iloc[-2] and k.iloc[-1] > d.iloc[-1]: flags.append("kd_gold")
        if k.iloc[-2] >= d.iloc[-2] and k.iloc[-1] < d.iloc[-1]: flags.append("kd_dead")
        if osc.iloc[-2] <= 0 < osc.iloc[-1]: flags.append("macd_up")
        if osc.iloc[-2] >= 0 > osc.iloc[-1]: flags.append("macd_down")
        if prev <= ma20.iloc[-2] and cur > ma20.iloc[-1]: flags.append("ma20")
        if prev >= ma20.iloc[-2] and cur < ma20.iloc[-1]: flags.append("ma20_down")
        if len(g) >= 61:
            if prev <= ma60.iloc[-2] and cur > ma60.iloc[-1]: flags.append("ma60")
            if prev >= ma60.iloc[-2] and cur < ma60.iloc[-1]: flags.append("ma60_down")
        if not flags:
            continue
        r = g.iloc[-1]
        items.append({"code": code, "name": r["name"], "market": _out_market(r["market"]), "date": last,
                      "close": float(cur), "prev": float(prev), "pct": round((cur / prev - 1) * 100, 2),
                      "vol_lots": int(round(v.iloc[-1])), "flags": flags, "bias5": round(bias5, 2),
                      "kd": {"k": round(k.iloc[-1], 1), "d": round(d.iloc[-1], 1)},
                      "macd": {"dif": round(dif.iloc[-1], 2), "macd": round(macd.iloc[-1], 2), "osc": round(osc.iloc[-1], 2)},
                      "foreign_lots": _clean(r["f"]), "trust_lots": _clean(r["t"])})
    return {"date": last, "history_days": hist, "min_lots": min_lots, "bias_th": bias_th,
            "count": len(items), "items": items, "sources": ["收盤行情（tw-stock-datalake）"]}
