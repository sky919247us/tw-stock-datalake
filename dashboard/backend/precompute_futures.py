"""盤後彙整：台指期三大法人逐日歷史 → dashboard/market_futures.json（/api/market-futures-history 讀取），
並把當日全部商品另存 dashboard/futures_insti/<date>.json（/api/futures?date= 讀取）。

  DATALAKE_LOCAL=D:/lake python precompute_futures.py
來源是期交所官方 OpenAPI，只有最新一個交易日，所以每天累積、併入舊檔；某天的排程全部沒跑，該日就會缺。
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import time

KEY = "dashboard/market_futures.json"
DAY_KEY = "dashboard/futures_insti/{date}.json"
KEEP = 250


def load_old(blob) -> dict[str, dict]:
    """只有「檔案確定不存在」才當成空的；其他讀取錯誤照樣丟出，因為歷史無法重抓，不能被只有一天的新檔蓋掉。
    （R2Store.exists 遇到任何錯誤都回 False，不能拿來判斷。）"""
    try:
        raw = blob.get(KEY)
    except FileNotFoundError:
        return {}
    except Exception as e:
        if getattr(e, "response", {}).get("Error", {}).get("Code") == "NoSuchKey":
            return {}
        raise
    return {r["date"]: r for r in json.loads(raw)["days"]}


def run(st, blob) -> None:  # st 保留介面一致，未使用
    from app import tabs_impl

    old = load_old(blob)

    async def fetch():
        # 共用的 httpx client 綁在前一個 asyncio.run 的事件迴圈（已關閉），這裡重建
        from app.sources import http
        http._client = None
        insti = await tabs_impl.insti_latest(force=True)
        try:
            closes = await tabs_impl.taiex_closes("3mo")
        except Exception as ex:
            print(f"! 加權指數收盤抓取失敗：{ex!r}")
            closes = {}
        return insti, closes

    insti, closes = asyncio.run(fetch())
    if not tabs_impl.insti_complete(insti):
        raise RuntimeError("期交所 OpenAPI 三大法人期貨抓取失敗或台指期身份別不完整")
    new = tabs_impl.hist_rows(insti, closes)
    last = max(old) if old else None
    for r in new:
        if r.get("close") is None and r["date"] in old:
            r["close"] = old[r["date"]].get("close")
        old[r["date"]] = r
    for d, r in old.items():  # 前次抓取時還沒有收盤價的日子補上
        if r.get("close") is None:
            r["close"] = closes.get(d)
    date = new[-1]["date"]
    missing = [d for d in sorted(closes) if last and last < d < date and d not in old]
    if missing:
        print(f"! 期貨法人缺 {len(missing)} 個交易日（OpenAPI 無法回補）：{','.join(missing)}")
    now = dt.datetime.now(tabs_impl.TZ).strftime("%Y-%m-%d %H:%M")
    dump = lambda x: json.dumps(x, ensure_ascii=False).encode("utf-8")
    blob.put(DAY_KEY.format(date=date), dump({"date": date, "updated": now, "rows": [r for r in insti if r["date"] == date]}))
    days = [old[k] for k in sorted(old)][-KEEP:]
    blob.put(KEY, dump({"count": len(days), "updated": now, "days": days}))
    print(f"✓ market_futures: {'新增' if date != last else '更新'} {date}，共 {len(days)} 日，最新 {days[-1]['date']}")


if __name__ == "__main__":
    from app.datalake_store import open_blob_store
    t = time.time()
    run(None, open_blob_store())
    print(f"耗時 {time.time() - t:.1f}s")
