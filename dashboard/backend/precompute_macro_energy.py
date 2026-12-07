"""EIA 能源庫存週報 → dashboard/macro_energy.json（/api/macro/energy）。

EIA API v2 無金鑰回 403（API_KEY_MISSING，已實測），因此預設改用免金鑰 bulk 檔 PET.zip（約 56MB）：
先 HEAD 比對 Last-Modified，沒變就沿用上次結果不下載（每日排程跑也只在 EIA 更新後下載一次）；
有設環境變數 EIA_API_KEY 時改走 API v2 /seriesid（不下載 bulk）。
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import zipfile

import httpx

from precompute_macro_common import UA, http_get, load_json, now_tw, put_json

BULK = "https://www.eia.gov/opendata/bulk/PET.zip"
API = "https://api.eia.gov/v2/seriesid/{sid}"
SERIES = [  # (bulk series_id, 名稱, 單位)
    ("PET.WCESTUS1.W", "商業原油庫存（不含SPR）", "千桶"),
    ("PET.WGTSTUS1.W", "汽油庫存", "千桶"),
    ("PET.WDISTUS1.W", "餾分油庫存", "千桶"),
    ("PET.WPULEUS3.W", "煉油廠開工率", "%"),
]
KEEP = 260  # 存約 5 年週資料（前端只畫 52 週）
KEY = "dashboard/macro_energy.json"


def _from_bulk() -> tuple[dict[str, list], str]:
    want = {s for s, _, _ in SERIES}
    with tempfile.TemporaryFile() as tf:
        with httpx.stream("GET", BULK, headers={"User-Agent": UA}, timeout=600, follow_redirects=True) as r:
            r.raise_for_status()
            for chunk in r.iter_bytes(1 << 20):
                tf.write(chunk)
        tf.seek(0)
        z = zipfile.ZipFile(tf)
        out: dict[str, list] = {}
        with z.open(z.namelist()[0]) as f:
            for line in f:
                if b'"series_id":"PET.W' not in line:
                    continue
                j = json.loads(line)
                sid = j.get("series_id")
                if sid in want:
                    out[sid] = sorted([f"{d[:4]}-{d[4:6]}-{d[6:8]}", v] for d, v in j.get("data", []) if v is not None)
                    if len(out) == len(want):
                        break
    return out, "EIA bulk 檔 PET.zip（免金鑰）"


def _from_api(key: str) -> tuple[dict[str, list], str]:
    out = {}
    for sid, _, _ in SERIES:
        sid2 = sid[4:-2]  # PET.WCESTUS1.W -> WCESTUS1（v2 /seriesid 也接受完整舊 ID；此處用完整 ID）
        r = http_get(API.format(sid=sid), params={"api_key": key, "length": KEEP,
                                                 "sort[0][column]": "period", "sort[0][direction]": "desc"})
        rows = r.json()["response"]["data"]
        out[sid] = sorted([x["period"], float(x["value"])] for x in rows if x.get("value") is not None)
        if not out[sid]:
            raise RuntimeError(f"EIA API {sid2} 無資料")
    return out, "EIA API v2（EIA_API_KEY）"


def build(blob) -> dict | None:
    old = load_json(blob, KEY) or {}
    key = os.environ.get("EIA_API_KEY", "").strip()
    lm = ""
    if key:
        data, src = _from_api(key)
    else:
        try:
            lm = httpx.head(BULK, headers={"User-Agent": UA}, timeout=60, follow_redirects=True).headers.get("Last-Modified", "")
        except Exception as e:
            print(f"  EIA bulk HEAD 失敗: {e!r}")
        if lm and old.get("bulk_last_modified") == lm and old.get("series"):
            print(f"  EIA bulk 未更新（{lm}），沿用上次結果")
            return None
        data, src = _from_bulk()
    series = []
    for sid, name, unit in SERIES:
        rows = data.get(sid) or []
        if not rows:
            series.append({"id": sid, "name": name, "unit": unit, "available": False})
            continue
        rows = rows[-KEEP:]
        last, prev = rows[-1], rows[-2] if len(rows) > 1 else None
        y52 = rows[-52:]
        vals = [v for _, v in y52]
        yago = rows[-53] if len(rows) >= 53 else None
        series.append({"id": sid, "name": name, "unit": unit, "available": True, "date": last[0], "value": last[1],
                       "chg": round(last[1] - prev[1], 2) if prev else None,
                       "yoy": round(last[1] - yago[1], 2) if yago else None,
                       "min_52w": min(vals), "max_52w": max(vals), "rows": rows})
    if not any(s.get("available") for s in series):
        raise RuntimeError("EIA 四個序列皆無資料")
    return {"updated": now_tw(), "week": max(s["date"] for s in series if s.get("available")),
            "series": series, "source": src, "bulk_last_modified": lm}


def run(st, blob) -> None:
    data = build(blob)
    if data is None:
        return
    put_json(blob, KEY, data)
    s = "、".join(f"{x['name']} {x['value']}({x['chg']:+})" for x in data["series"] if x.get("available"))
    print(f"✓ macro_energy 週 {data['week']}：{s}（{data['source']}）")


if __name__ == "__main__":
    from app.datalake_store import open_blob_store
    run(None, open_blob_store())
