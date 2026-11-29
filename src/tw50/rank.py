"""合格母體 + 調整前總市值排名。"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from . import fetch


def build_universe(cutoff: dt.date, full_delivery: set[str] | None = None) -> pd.DataFrame:
    """上市普通股（以 t187ap03_L 有登記的公司為準，自動排除 ETF/權證/特別股），
    排除全額交割股。市值 = 收盤價 × 發行股數（不乘流通率）。"""
    px = fetch.fetch_daily_close(cutoff)
    basic = fetch.fetch_company_basic()
    uni = px.merge(basic, on="code", how="inner")
    uni = uni[uni["close"].notna() & (uni["shares"] > 0)]
    if full_delivery:
        uni = uni[~uni["code"].isin(full_delivery)]
    uni = uni.assign(full_mcap=uni["close"] * uni["shares"])
    ff_path = fetch.ROOT / "data" / "freefloat.csv"   # 欄位 code,freefloat（0~1），可選
    if ff_path.exists():
        ff = pd.read_csv(ff_path, dtype={"code": str})
        uni = uni.merge(ff[["code", "freefloat"]], on="code", how="left")
    return rank_by_mcap(uni)


def rank_by_mcap(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("full_mcap", ascending=False).reset_index(drop=True)
    df["rank"] = range(1, len(df) + 1)
    return df
