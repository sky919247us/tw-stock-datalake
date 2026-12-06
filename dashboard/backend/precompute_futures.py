"""盤後彙整：台指期三大法人逐日歷史 → dashboard/market_futures.json（/api/market-futures-history 讀取）。

  DATALAKE_LOCAL=D:/lake python precompute_futures.py
第一次回補約 120 個交易日（期交所區間 CSV，每段 ≤ 30 天、間隔 ≥1.5 秒），之後只補舊 JSON 之後的新日並合併。
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import time

KEY = "dashboard/market_futures.json"
BACKFILL_DAYS = 175   # 日曆天，約 120 個交易日
KEEP = 250
GAP = 1.5


def run(st, blob) -> None:  # st 保留介面一致，未使用
    from app import tabs_impl

    try:
        old = {r["date"]: r for r in json.loads(blob.get(KEY)).get("days", [])}
    except Exception:
        old = {}
    today = dt.datetime.now(tabs_impl.TZ).date()
    start = (max(dt.date.fromisoformat(max(old)) - dt.timedelta(days=3), today - dt.timedelta(days=BACKFILL_DAYS))
             if old else today - dt.timedelta(days=BACKFILL_DAYS))

    async def fetch():
        # 共用的 httpx client 綁在前一個 asyncio.run 的事件迴圈（已關閉），這裡重建
        from app.sources import http
        http._client = None
        end = await tabs_impl.latest_insti_date() or today
        await asyncio.sleep(GAP)
        ins, s = [], start
        while s <= end:
            e = min(s + dt.timedelta(days=29), end)
            ins += await tabs_impl.insti_csv(s.isoformat(), e.isoformat(), "TXF")
            s = e + dt.timedelta(days=1)
            if s <= end:
                await asyncio.sleep(GAP)
        await asyncio.sleep(GAP)
        rng = "1y" if (today - start).days > 150 else "6mo" if (today - start).days > 80 else "3mo"
        try:
            closes = await tabs_impl.taiex_closes(rng)
        except Exception as ex:
            print(f"! 加權指數收盤抓取失敗：{ex!r}")
            closes = {}
        return tabs_impl.hist_rows(ins, closes)

    new = asyncio.run(fetch())
    for r in new:
        if r.get("close") is None and r["date"] in old:
            r["close"] = old[r["date"]].get("close")
        old[r["date"]] = r
    days = [old[k] for k in sorted(old)][-KEEP:]
    now = dt.datetime.now(tabs_impl.TZ).strftime("%Y-%m-%d %H:%M")
    blob.put(KEY, json.dumps({"count": len(days), "updated": now, "days": days}, ensure_ascii=False).encode("utf-8"))
    print(f"✓ market_futures: 抓 {len(new)} 日（自 {start}），共 {len(days)} 日，最新 {days[-1]['date'] if days else '-'}")


if __name__ == "__main__":
    from app.datalake_store import open_blob_store
    t = time.time()
    run(None, open_blob_store())
    print(f"耗時 {time.time() - t:.1f}s")
