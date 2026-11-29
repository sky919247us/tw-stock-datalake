"""由最新已知成分股 + 歷次公告，倒推各季審「審核前」成分股。"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ANCHOR = ROOT / "data" / "constituents" / "2026Q3_after.csv"   # MoneyDJ 0050 持股 2026/10/31
ANNOUNCE = ROOT / "data" / "announcements.csv"


def members_before(quarter: str) -> set[str]:
    """quarter 如 '2026Q3'：回傳該季審生效前的成分股代號。"""
    cur = set(pd.read_csv(ANCHOR, dtype=str)["code"])
    ann = pd.read_csv(ANNOUNCE, dtype=str)
    for q in sorted(ann["quarter"].unique(), reverse=True):
        if q < quarter:
            break
        a = ann[ann.quarter == q]
        cur -= set(a[a.action == "add"].code)
        cur |= set(a[a.action == "delete"].code)
    return cur


def official(quarter: str) -> tuple[set[str], set[str]]:
    ann = pd.read_csv(ANNOUNCE, dtype=str)
    a = ann[ann.quarter == quarter]
    return set(a[a.action == "add"].code), set(a[a.action == "delete"].code)
