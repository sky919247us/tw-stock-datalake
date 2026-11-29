"""季審時間軸：截止日、公告日、執行日、實施日。"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


_HOL_CACHE: set[dt.date] | None = None


def load_holidays() -> set[dt.date]:
    """config.yaml 手動清單 ∪ data/holidays.csv（證交所年度休市日表，由 tw50.holidays 產生）。"""
    global _HOL_CACHE
    if _HOL_CACHE is None:
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
        hol = {dt.date.fromisoformat(str(d)) for d in cfg.get("holidays", [])}
        p = ROOT / "data" / "holidays.csv"
        if p.exists():
            import csv
            with p.open(encoding="utf-8") as f:
                hol |= {dt.date.fromisoformat(r["date"]) for r in csv.DictReader(f)}
        _HOL_CACHE = hol
    return _HOL_CACHE


def is_trading_day(d: dt.date, holidays: set[dt.date]) -> bool:
    return d.weekday() < 5 and d not in holidays


def prev_trading_day(d: dt.date, holidays: set[dt.date]) -> dt.date:
    while not is_trading_day(d, holidays):
        d -= dt.timedelta(days=1)
    return d


def next_trading_day(d: dt.date, holidays: set[dt.date]) -> dt.date:
    while not is_trading_day(d, holidays):
        d += dt.timedelta(days=1)
    return d


def nth_friday(year: int, month: int, n: int) -> dt.date:
    first = dt.date(year, month, 1)
    offset = (4 - first.weekday()) % 7
    return first + dt.timedelta(days=offset + 7 * (n - 1))


@dataclass(frozen=True)
class ReviewDates:
    cutoff: dt.date
    announce: dt.date
    execution: dt.date
    effective: dt.date


def get_review_dates(year: int, quarter: int, holidays: set[dt.date] | None = None) -> ReviewDates:
    """quarter 1..4 對應審核月 3/6/9/12。"""
    if quarter not in (1, 2, 3, 4):
        raise ValueError("quarter must be 1..4")
    hol = load_holidays() if holidays is None else holidays
    month = quarter * 3
    third_fri = nth_friday(year, month, 3)
    execution = prev_trading_day(third_fri, hol)          # 第三個週五休市 → 提前
    effective = next_trading_day(third_fri + dt.timedelta(days=1), hol)
    nominal_monday = third_fri + dt.timedelta(days=3)      # 生效週的星期一
    cutoff = prev_trading_day(nominal_monday - dt.timedelta(weeks=4), hol)  # 未確認：截止日遇休市的處理
    announce = prev_trading_day(nth_friday(year, month, 1), hol)
    return ReviewDates(cutoff, announce, execution, effective)
