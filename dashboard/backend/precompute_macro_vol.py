"""波動率儀表 → dashboard/macro_vol.json（/api/macro/vol）。

來源：Cboe 指數歷史 CSV（cdn-api.cboe.com，免金鑰）：VIX、VIX9D、VVIX、VXEEM、OVX、GVZ。
  分位數＝最新值在近 1 年（約 252 個交易日）收盤中的百分位。VIX9D/VIX > 1 代表短天期壓力高於 30 天。
"""
from __future__ import annotations

import csv
import io

from precompute_macro_common import http_get, now_tw, pct_rank, put_json

URL = "https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{s}_History.csv"
SYMS = [("VIX", "S&P 500 30 天波動率"), ("VIX9D", "S&P 500 9 天波動率"), ("VVIX", "VIX 的波動率"),
        ("VXEEM", "新興市場 ETF 波動率"), ("OVX", "原油 ETF 波動率"), ("GVZ", "黃金 ETF 波動率")]
N = 252


def _series(sym: str) -> list[tuple[str, float]]:
    txt = http_get(URL.format(s=sym)).text
    rd = csv.reader(io.StringIO(txt.lstrip("﻿")))
    head = next(rd)
    ci = head.index("CLOSE") if "CLOSE" in head else len(head) - 1  # VVIX/OVX/GVZ 只有一欄數值
    out = []
    for r in rd:
        try:
            m, d, y = r[0].split("/")
            out.append((f"{y}-{int(m):02d}-{int(d):02d}", float(r[ci])))
        except (ValueError, IndexError):
            continue
    out.sort()
    return out


def build() -> dict:
    items, raw, errs = [], {}, []
    for sym, label in SYMS:
        try:
            s = _series(sym)
        except Exception as e:
            errs.append(f"{sym}: {e!r}")
            items.append({"symbol": sym, "label": label, "available": False})
            continue
        raw[sym] = dict(s)
        tail = s[-N:]
        last_d, last_v = tail[-1]
        prev_v = tail[-2][1] if len(tail) > 1 else None
        vals = [v for _, v in tail]
        items.append({"symbol": sym, "label": label, "available": True, "date": last_d, "value": last_v,
                      "chg": round(last_v - prev_v, 2) if prev_v is not None else None,
                      "chg_pct": round((last_v / prev_v - 1) * 100, 2) if prev_v else None,
                      "pct_1y": pct_rank(vals, last_v), "min_1y": min(vals), "max_1y": max(vals),
                      "spark": [[d, round(v, 2)] for d, v in tail]})
    if not raw:
        raise RuntimeError("Cboe 全部抓取失敗：" + "; ".join(errs))
    ratio = []
    if "VIX" in raw and "VIX9D" in raw:
        common = sorted(set(raw["VIX"]) & set(raw["VIX9D"]))[-N:]
        ratio = [[d, round(raw["VIX9D"][d] / raw["VIX"][d], 3)] for d in common if raw["VIX"][d]]
    return {"updated": now_tw(), "items": items,
            "ratio_9d_30d": {"rows": ratio, "latest": ratio[-1] if ratio else None,
                             "days_above_1_1y": sum(1 for _, v in ratio if v > 1)},
            "errors": errs, "source": "Cboe 指數歷史 CSV（cdn-api.cboe.com）"}


def run(st, blob) -> None:
    data = build()
    put_json(blob, "dashboard/macro_vol.json", data)
    s = "、".join(f"{i['symbol']} {i['value']}" for i in data["items"] if i.get("available"))
    r = data["ratio_9d_30d"]["latest"]
    print(f"✓ macro_vol {s}；VIX9D/VIX {r[1] if r else '-'}" + (f"（失敗：{data['errors']}）" if data["errors"] else ""))


if __name__ == "__main__":
    from app.datalake_store import open_blob_store
    run(None, open_blob_store())
