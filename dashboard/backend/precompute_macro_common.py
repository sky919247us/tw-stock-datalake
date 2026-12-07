"""總經分頁預算共用小工具（HTTP、JSON 讀寫、美國財政部殖利率 CSV）。"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import time

import httpx

UA = "tw-stock-dashboard/1.0 (macro precompute; python-httpx)"  # 一般程式 UA，不偽裝瀏覽器
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
            "{y}/all?type={t}&field_tdr_date_value={y}&page&_format=csv")


def http_get(url: str, *, timeout: float = 60, retries: int = 2, **kw) -> httpx.Response:
    last = None
    for i in range(retries + 1):
        try:
            r = httpx.get(url, headers={"User-Agent": UA}, timeout=timeout, follow_redirects=True, **kw)
            r.raise_for_status()
            return r
        except Exception as e:  # 暫時性錯誤重試
            last = e
            time.sleep(2 * (i + 1))
    raise last  # type: ignore[misc]


def load_json(blob, key: str, default=None):
    try:
        return json.loads(blob.get(key))
    except Exception:
        return default


def put_json(blob, key: str, obj) -> None:
    blob.put(key, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def now_tw() -> str:
    return (dt.datetime.utcnow() + dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")


def _mdy(s: str) -> str:
    m, d, y = s.split("/")
    return f"{y}-{int(m):02d}-{int(d):02d}"


def treasury(kind: str, years: list[int]) -> tuple[list[str], dict[str, dict[str, float]]]:
    """kind: daily_treasury_yield_curve / daily_treasury_real_yield_curve。
    回 (天期欄名, {YYYY-MM-DD: {天期: 殖利率%}})；某年抓不到就略過（例如年初新年度尚無檔）。"""
    cols: list[str] = []
    out: dict[str, dict[str, float]] = {}
    for y in years:
        try:
            txt = http_get(TREASURY.format(y=y, t=kind)).text
        except Exception as e:
            print(f"  treasury {kind} {y} 失敗: {e!r}")
            continue
        rd = csv.reader(io.StringIO(txt.lstrip("﻿")))
        head = next(rd, [])
        for c in head[1:]:
            if c not in cols:
                cols.append(c)
        for row in rd:
            if not row or not row[0]:
                continue
            vals = {}
            for c, v in zip(head[1:], row[1:]):
                try:
                    vals[c] = float(v)
                except ValueError:
                    pass
            out[_mdy(row[0])] = vals
    return cols, out


def pct_rank(values: list[float], x: float) -> float | None:
    """x 在 values 中的百分位（0–100，含等於）。"""
    vs = [v for v in values if v is not None]
    if not vs or x is None:
        return None
    return round(100.0 * sum(1 for v in vs if v <= x) / len(vs), 1)
