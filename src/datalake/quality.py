"""每日資料品質檢查：與前一個有資料的交易日比較。
- 筆數變動超過 ±20%
- 普通股（4 碼代號）收盤價變動超過 ±50%（台股漲跌幅上限 10%，超過多半是減資、分割或資料錯誤）
- 收盤價欄位大量缺值"""
from __future__ import annotations

import datetime as dt
import io

import pandas as pd

PRICE_COL = {"twse_price": ("證券代號", "收盤價"), "tpex_price": ("代號", "收盤")}


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", ""), errors="coerce")


def previous(store, key_fn, ds: str, d: dt.date, max_back: int = 10):
    for i in range(1, max_back + 1):
        p = d - dt.timedelta(days=i)
        if p.weekday() >= 5:
            continue
        k = key_fn(ds, p)
        if store.exists(k):
            return p, pd.read_parquet(io.BytesIO(store.get(k)))
    return None, None


def check(store, key_fn, ds: str, d: dt.date, df: pd.DataFrame) -> list[str]:
    warns = []
    pdate, prev = previous(store, key_fn, ds, d)
    if prev is None:
        return warns
    if len(prev) and abs(len(df) - len(prev)) / len(prev) > 0.2:
        warns.append(f"{ds} 筆數 {len(prev)}（{pdate}）→ {len(df)}（{d}），變動超過 20%")
    if ds in PRICE_COL:
        code, col = PRICE_COL[ds]
        if code in df and col in df and code in prev and col in prev:
            a = prev[[code, col]].assign(p=_num(prev[col]))
            b = df[[code, col]].assign(c=_num(df[col]))
            na = b[b[code].astype(str).str.fullmatch(r"\d{4}")].c.isna().mean()  # 只看普通股（權證常無成交）
            if na > 0.5:
                warns.append(f"{ds} 收盤價有 {na:.0%} 缺值")
            m = a.merge(b, on=code)
            m = m[m[code].str.fullmatch(r"\d{4}") & (m.p > 0) & (m.c > 0)]
            m["chg"] = m.c / m.p - 1
            jump = m[m.chg.abs() > 0.5]
            for _, r in jump.head(10).iterrows():
                warns.append(f"{ds} {r[code]} 收盤 {r.p:g} → {r.c:g}（{r.chg:+.0%}），請確認是否減資／分割")
    return warns
