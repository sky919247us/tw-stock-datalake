"""美債殖利率曲線 → dashboard/macro_yields.json（/api/macro/yields）。

來源：美國財政部 Daily Treasury Par Yield Curve Rates、Daily Treasury Par Real Yield Curve Rates（CSV，免金鑰）。
  10Y 盈虧平衡通膨 ≈ 10Y 名目 − 10Y 實質（TIPS）。
  cd dashboard/backend && DATALAKE_LOCAL=<dir> python precompute_macro_yields.py
"""
from __future__ import annotations

import datetime as dt

from precompute_macro_common import now_tw, put_json, treasury

ORDER = ["1 Mo", "1.5 Month", "2 Mo", "3 Mo", "4 Mo", "6 Mo", "1 Yr", "2 Yr", "3 Yr", "5 Yr", "7 Yr", "10 Yr", "20 Yr", "30 Yr"]
LABEL = {"1 Mo": "1M", "1.5 Month": "6W", "2 Mo": "2M", "3 Mo": "3M", "4 Mo": "4M", "6 Mo": "6M", "1 Yr": "1Y",
         "2 Yr": "2Y", "3 Yr": "3Y", "5 Yr": "5Y", "7 Yr": "7Y", "10 Yr": "10Y", "20 Yr": "20Y", "30 Yr": "30Y"}


def _on_or_before(dates: list[str], target: str) -> str | None:
    c = [d for d in dates if d <= target]
    return c[-1] if c else None


def build() -> dict:
    y = dt.date.today().year
    cols, nom = treasury("daily_treasury_yield_curve", [y - 1, y])
    _, real = treasury("daily_treasury_real_yield_curve", [y - 1, y])
    if not nom:
        raise RuntimeError("財政部名目殖利率 CSV 抓取失敗")
    dates = sorted(nom)
    last = dates[-1]
    prev = dates[-2] if len(dates) > 1 else None
    ld = dt.date.fromisoformat(last)
    d1m = _on_or_before(dates, (ld - dt.timedelta(days=30)).isoformat())
    d1y = _on_or_before(dates, (ld - dt.timedelta(days=365)).isoformat())
    tenors = [c for c in ORDER if c in cols]

    def curve(d):
        if not d:
            return None
        return {"date": d, "points": [[LABEL[c], nom[d].get(c)] for c in tenors]}

    since = (ld - dt.timedelta(days=366)).isoformat()
    spreads, be = [], []
    for d in dates:
        if d < since:
            continue
        v = nom[d]
        s210 = round((v["10 Yr"] - v["2 Yr"]) * 100) if "10 Yr" in v and "2 Yr" in v else None
        s310 = round((v["10 Yr"] - v["3 Mo"]) * 100) if "10 Yr" in v and "3 Mo" in v else None
        spreads.append([d, s210, s310])
        r = real.get(d, {}).get("10 YR")
        if r is not None and "10 Yr" in v:
            be.append([d, round(v["10 Yr"] - r, 2), r, v["10 Yr"]])
    table = []
    for c in tenors:
        cur = nom[last].get(c)
        p = nom[prev].get(c) if prev else None
        m = nom[d1m].get(c) if d1m else None
        yy = nom[d1y].get(c) if d1y else None
        table.append({"tenor": LABEL[c], "yield": cur,
                      "chg_1d_bp": round((cur - p) * 100) if cur is not None and p is not None else None,
                      "chg_1m_bp": round((cur - m) * 100) if cur is not None and m is not None else None,
                      "chg_1y_bp": round((cur - yy) * 100) if cur is not None and yy is not None else None})
    inv_days = sum(1 for _, a, _b in spreads if a is not None and a < 0)
    return {
        "updated": now_tw(), "date": last,
        "curves": {"today": curve(last), "m1": curve(d1m), "y1": curve(d1y)},
        "table": table,
        "spreads": {"fields": ["date", "2s10s_bp", "3m10y_bp"], "rows": spreads,
                    "latest": spreads[-1] if spreads else None, "inverted_days_2s10s_1y": inv_days},
        "breakeven": {"fields": ["date", "breakeven10y", "real10y", "nominal10y"], "rows": be,
                      "latest": be[-1] if be else None},
        "source": "美國財政部 Daily Treasury Par Yield Curve / Par Real Yield Curve Rates（CSV）",
    }


def run(st, blob) -> None:
    data = build()
    put_json(blob, "dashboard/macro_yields.json", data)
    sp = data["spreads"]["latest"]
    be = data["breakeven"]["latest"]
    print(f"✓ macro_yields {data['date']} 2s10s {sp[1] if sp else '-'}bp 3m10y {sp[2] if sp else '-'}bp "
          f"BE10Y {be[1] if be else '-'}%")


if __name__ == "__main__":
    from app.datalake_store import open_blob_store
    run(None, open_blob_store())
