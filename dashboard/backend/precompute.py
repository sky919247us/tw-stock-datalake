"""盤後預先計算法人排行、籌碼選股、技術選股，寫成 JSON 存到 R2 的 dashboard/ 底下。

  cd dashboard/backend && python precompute.py            # 讀寫 R2（R2_* 環境變數）
  DATALAKE_LOCAL=D:/lake python precompute.py              # 讀寫本機 lake
Cloud Run 上的後端只讀這些 JSON，不必把全市場資料載入記憶體。
"""
from __future__ import annotations

import json
import os
import sys

from app.datalake_store import DatalakeStore, open_blob_store
from app import analytics

PRECOMPUTED = {
    "rankings_twse": lambda st: analytics.rankings(st, "twse"),
    "rankings_tpex": lambda st: analytics.rankings(st, "tpex"),
    "chipscreens": analytics.chip_screens,
    "techscreens": analytics.tech_screens,
}


RECENT_DAYS = 260  # 約一年交易日；個股籌碼／日線查詢用


def export_recent(st, blob) -> None:
    import tempfile
    since = st.recent_dates(RECENT_DAYS)[0]
    path = os.path.join(tempfile.gettempdir(), "recent.parquet").replace("\\", "/")
    with st._lock:
        st._connect().execute(f"""COPY (
            SELECT p.date, p.market, p.code, p.name, p.open, p.high, p.low, p.close, p.volume,
                   i.foreign_net, i.trust_net, i.dealer_net, i.total_net
            FROM price p LEFT JOIN insti i ON i.code=p.code AND i.date=p.date
            WHERE p.date >= CAST('{since}' AS DATE)
            ORDER BY p.code, p.date) TO '{path}' (FORMAT PARQUET, COMPRESSION ZSTD)""")
    with open(path, "rb") as f:
        blob.put("dashboard/recent.parquet", f.read())
    print(f"✓ recent.parquet since {since}, {os.path.getsize(path)//1024} KB")


def main() -> int:
    os.environ["DATALAKE_MODE"] = "full"  # 預算一律讀完整 datalake
    st = DatalakeStore()
    blob = open_blob_store()
    failed = []
    try:
        export_recent(st, blob)
    except Exception as e:
        failed.append("recent")
        print(f"✗ recent: {e}", file=sys.stderr)
    for name, fn in PRECOMPUTED.items():
        try:
            data = fn(st)
            blob.put(f"dashboard/{name}.json", json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"))
            print(f"✓ {name}", data.get("date") or data.get("insti_date"))
        except Exception as e:  # 單項失敗不影響其他項；後端會沿用上次的 JSON
            failed.append(name)
            print(f"✗ {name}: {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
