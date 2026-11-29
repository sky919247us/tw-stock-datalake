"""納入股事件研究：公告日收盤 → 執行日收盤的每日超額報酬（相對 0050，含息還原）。
python -m tw50.event_study"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import pandas as pd
import requests

from .calendar import get_review_dates

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "stock_day"
UA = {"User-Agent": "Mozilla/5.0 tw50-predictor"}


def _roc(s: str) -> dt.date:
    y, m, d = s.strip().split("/")
    return dt.date(int(y) + 1911, int(m), int(d))


def _f(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return float("nan")


def stock_month(code: str, year: int, month: int) -> pd.DataFrame:
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / f"{code}_{year}{month:02d}.json"
    if not p.exists():
        url = f"https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={year}{month:02d}01&stockNo={code}"
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        p.write_text(r.text, encoding="utf-8")
        time.sleep(1.5)  # 避免被 TWSE 限流
    d = json.loads(p.read_text(encoding="utf-8"))
    rows = [{"date": _roc(r[0]), "open": _f(r[3]), "high": _f(r[4]), "close": _f(r[6])} for r in d.get("data", [])]
    return pd.DataFrame(rows)


def exdiv_month(year: int, month: int) -> dict[tuple[str, dt.date], float]:
    """TWT49U 除權息：回傳 {(代號, 除權息日): 還原因子 = 除權息前收盤 ÷ 除權息參考價}。"""
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / f"TWT49U_{year}{month:02d}.json"
    if not p.exists():
        end = (dt.date(year, month, 1) + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
        url = ("https://www.twse.com.tw/exchangeReport/TWT49U?response=json"
               f"&startDate={year}{month:02d}01&endDate={end:%Y%m%d}")
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        p.write_text(r.text, encoding="utf-8")
        time.sleep(1.5)
    d = json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for row in d.get("data", []):
        try:
            y, rest = row[0].split("年")
            m, rest = rest.split("月")
            day = dt.date(int(y) + 1911, int(m), int(rest.rstrip("日")))
            before, ref = _f(row[3]), _f(row[4])
            if before > 0 and ref > 0:
                out[(row[1].strip(), day)] = before / ref
        except (ValueError, IndexError):
            continue
    return out


def window(code: str, start: dt.date, end: dt.date, total_return: bool = True) -> pd.DataFrame:
    """日資料；total_return=True 時 open/close 改為含息還原（除息日起乘上還原因子），原始價放在 *_raw。"""
    months, d = set(), start.replace(day=1)
    while d <= end:
        months.add((d.year, d.month))
        d = (d + dt.timedelta(days=32)).replace(day=1)
    df = pd.concat([stock_month(code, y, m) for y, m in sorted(months)])
    df = df[(df.date >= start) & (df.date <= end)].sort_values("date").reset_index(drop=True)
    df["open_raw"], df["close_raw"] = df.open, df.close
    if total_return and len(df):
        ex = {}
        for y, m in sorted(months):
            ex.update(exdiv_month(y, m))
        f = df.date.map(lambda x: ex.get((code, x), 1.0))
        cum = f.cumprod()
        df["open"], df["close"] = df.open * cum, df.close * cum
    return df


def study() -> pd.DataFrame:
    ann = pd.read_csv(ROOT / "data" / "announcements.csv", dtype=str)
    adds = ann[ann.action == "add"]
    out = []
    for _, a in adds.iterrows():
        y, q = int(a.quarter[:4]), int(a.quarter[-1])
        rd = get_review_dates(y, q)
        s = window(a.code, rd.announce, rd.execution)
        b = window("0050", rd.announce, rd.execution)
        if len(s) < 3 or s.date.iloc[0] != rd.announce:
            print(f"略過 {a.quarter} {a['name']}：資料不足")
            continue
        m = s.merge(b, on="date", suffixes=("", "_b"))
        base, base_b = m.close.iloc[0], m.close_b.iloc[0]
        m["excess"] = (m.close / base) - (m.close_b / base_b)
        gap = (m.open.iloc[1] / base) - (m.open_b.iloc[1] / base_b)  # 跳空的超額部分
        path = m.excess.iloc[1:].reset_index(drop=True)
        peak_day = int(path.idxmax()) + 1
        out.append(
            {
                "quarter": a.quarter, "code": a.code, "name": a["name"],
                "gap_open": gap,                              # 公告收盤 → 次日開盤（絕對報酬）
                "excess_exec": path.iloc[-1],                 # 公告收盤 → 執行日收盤 超額
                "excess_from_next_open": (m.close.iloc[-1] / m.open.iloc[1]) - (m.close_b.iloc[-1] / m.open_b.iloc[1]),
                "peak_day": peak_day, "n_days": len(path),
                "peak_excess": path.max(),
                "days_before_exec": len(path) - peak_day,
                "path": [round(x, 4) for x in path],
            }
        )
    return pd.DataFrame(out)


def main():
    df = study()
    pd.set_option("display.width", 200)
    show = df.drop(columns="path").copy()
    for c in ["gap_open", "excess_exec", "excess_from_next_open", "peak_excess"]:
        show[c] = (show[c] * 100).round(1)
    print(show.to_string(index=False))
    print("\n平均（%）：", (df[["gap_open", "excess_exec", "excess_from_next_open", "peak_excess"]].mean() * 100).round(2).to_dict())
    print("中位數（%）：", (df[["gap_open", "excess_exec", "excess_from_next_open", "peak_excess"]].median() * 100).round(2).to_dict())
    print("高點距執行日天數分布：", df.days_before_exec.value_counts().sort_index().to_dict())
    # 平均每日路徑（以距執行日天數對齊）
    al = pd.DataFrame([dict(zip(range(-len(p) + 1, 1), p)) for p in df.path])
    print("平均超額路徑（距執行日 T-k）：", (al.mean().sort_index() * 100).round(2).to_dict())
    (ROOT / "reports").mkdir(exist_ok=True)
    df.to_csv(ROOT / "reports" / "event_study_adds.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
