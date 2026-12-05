"""盤後抓 ETF 每日完整持股（MoneyDJ），存快照並做昨今比對，寫到 R2：

  dashboard/active_etf/{code}/{date}.json   每日持股快照（主動式＋一般 ETF）
  dashboard/active_etf_{code}.json          主動式 ETF 昨今比對結果（/api/active-etf 讀）
  dashboard/etf_weights.json                一般 ETF 最新權重／股數（/api/etf-holdings 讀）

  cd dashboard/backend && python precompute_active_etf.py            # 讀寫 R2
  DATALAKE_LOCAL=D:/lake python precompute_active_etf.py              # 讀寫本機 lake
（不需 R2 寫入以外的東西；st 參數保留與 precompute.py 介面一致，未使用。）
"""
from __future__ import annotations

import json
import time

from app import etf_holdings_src as src


def _prev_snapshot(blob, code: str, date: str) -> dict | None:
    try:
        keys = blob.list(f"dashboard/active_etf/{code}/")
    except Exception:
        return None
    olds = sorted(k for k in keys if k.endswith(".json") and k.rsplit("/", 1)[-1][:-5] < date)
    if not olds:
        return None
    try:
        return json.loads(blob.get(olds[-1]))
    except Exception:
        return None


def _put(blob, key: str, obj) -> None:
    blob.put(key, json.dumps(obj, ensure_ascii=False).encode("utf-8"))


def run(st, blob) -> None:
    weights = {}
    for code in src.ACTIVE_ETFS + src.GENERAL_ETFS:
        try:
            snap = src.fetch_sync(code)
        except Exception as e:
            print(f"✗ {code} 持股抓取失敗: {e!r}")
            continue
        if not snap or not snap.get("date"):
            print(f"✗ {code} 無持股資料")
            continue
        prev = _prev_snapshot(blob, code, snap["date"])
        _put(blob, f"dashboard/active_etf/{code}/{snap['date']}.json", snap)
        if code in src.ACTIVE_ETFS:
            res = src.diff(snap, prev)
            res.update({"code": code, "name": snap.get("name", ""),
                        "source": "MoneyDJ 基金持股（Basic0007B）"})
            _put(blob, f"dashboard/active_etf_{code}.json", res)
            print(f"✓ active_etf_{code}.json {snap['date']} 持股 {len(snap['rows'])} 檔，"
                  f"比對前日 {res['prev_date'] or '無'}（加 {len(res['added'])}／減 {len(res['reduced'])}）")
        else:
            weights[code] = snap
            print(f"✓ {code} {snap['date']} 持股 {len(snap['rows'])} 檔")
        time.sleep(1)  # 對來源客氣一點
    if weights:
        _put(blob, "dashboard/etf_weights.json", weights)


if __name__ == "__main__":
    from app.datalake_store import open_blob_store
    run(None, open_blob_store())
