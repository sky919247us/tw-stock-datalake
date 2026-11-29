"""證交所年度休市日 → data/holidays.csv（calendar.load_holidays 會自動合併）。
python -m tw50.holidays 2013 2027"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "holidays.csv"
UA = {"User-Agent": "Mozilla/5.0 tw-stock-datalake"}


def fetch_year(year: int) -> list[tuple[str, str]]:
    r = requests.get(f"https://www.twse.com.tw/holidaySchedule/holidaySchedule?response=json&date={year}0101",
                     headers=UA, timeout=30)
    r.raise_for_status()
    d = json.loads(r.text)
    out = []
    for row in d.get("data", []):
        date, name = row[0].strip(), row[1].strip()
        # 表內也列「開始交易日」「最後交易日」等仍開市的日子，排除；
        # 「市場無交易，僅辦理結算交割作業」是休市，要保留
        if ("開始交易" in name or "最後交易" in name) and "無交易" not in name:
            continue
        try:
            day = dt.date.fromisoformat(date)
        except ValueError:
            continue
        if day.weekday() < 5:
            out.append((day.isoformat(), name))
    return out


def load_csv() -> dict[str, str]:
    if not OUT.exists():
        return {}
    with OUT.open(encoding="utf-8") as f:
        return {r["date"]: r["name"] for r in csv.DictReader(f)}


def update(years) -> int:
    rows = load_csv()
    for y in years:
        for d, n in fetch_year(y):
            rows[d] = n
        time.sleep(2)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "name"])
        w.writerows(sorted(rows.items()))
    return len(rows)


if __name__ == "__main__":
    a = [int(x) for x in sys.argv[1:]] or [dt.date.today().year, dt.date.today().year + 1]
    years = range(a[0], a[-1] + 1)
    print("休市日共", update(years), "天")
