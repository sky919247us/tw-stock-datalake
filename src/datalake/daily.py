"""每日抓取 → Parquet → R2。
  python -m datalake.daily                         # 最近一個交易日
  python -m datalake.daily --date 2026-11-27
  python -m datalake.daily --dates 2014-07-07,2021-04-19 --datasets twse_price --retry-empty   # 補指定缺日
  python -m datalake.daily --dates 2018-03-31,2018-12-22                # 補週六補班交易日（--dates 不過濾週末）
  python -m datalake.daily --backfill 2013-01-01 2013-12-31 --max-minutes 340
  python -m datalake.daily --local ../lake ...     # 寫到本機資料夾（測試）
物件路徑：
  {dataset}/year=YYYY/YYYY-MM-DD.parquet
  {dataset}/_empty/YYYY-MM-DD        （休市或無資料，避免重抓）
  raw/{dataset}/YYYY/YYYY-MM-DD.json.gz（原始回應，可重建）
  _status/latest.json                （最後成功日期與筆數）"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sys
import time

from . import quality
from .sources import DATASETS
from .store import open_store, to_parquet_bytes

TZ = dt.timezone(dt.timedelta(hours=8))


def key(ds, d):
    return f"{ds}/year={d.year}/{d.isoformat()}.parquet"


def run_day(store, d: dt.date, datasets, force=False, check_quality=False, warnings=None, retry_empty=False) -> dict:
    warnings = [] if warnings is None else warnings
    out = {}
    for ds in datasets:
        if not force and (store.exists(key(ds, d)) or (not retry_empty and store.exists(f"{ds}/_empty/{d.isoformat()}"))):
            out[ds] = "skip"
            continue
        try:
            df, raw = DATASETS[ds](d)
        except Exception as e:  # 單一資料集失敗不影響其他
            out[ds] = f"error: {e}"
            continue
        store.put(f"raw/{ds}/{d.year}/{d.isoformat()}.json.gz", gzip.compress(raw.encode("utf-8")))
        if df is None:
            store.put(f"{ds}/_empty/{d.isoformat()}", b"")
            out[ds] = "empty"
        else:
            if check_quality:
                try:
                    warnings.extend(quality.check(store, key, ds, d, df))
                except Exception as e:
                    warnings.append(f"{ds} 品質檢查本身出錯：{e}")
            store.put(key(ds, d), to_parquet_bytes(df))
            out[ds] = len(df)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--dates", help="逗號分隔的多個日期（補缺日用；不更新 latest.json）")
    ap.add_argument("--backfill", nargs=2, metavar=("START", "END"))
    ap.add_argument("--datasets", default=",".join(DATASETS))
    ap.add_argument("--local", help="寫入本機資料夾而非 R2")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--retry-empty", action="store_true", help="之前標記為無資料（_empty）的日期也重抓（來源格式修正後用）")
    ap.add_argument("--resume", action="store_true", help="回補時從 _status/backfill_cursor.txt 繼續")
    ap.add_argument("--max-minutes", type=float, default=330, help="回補時超過此時間就停（GitHub job 上限 6 小時）")
    a = ap.parse_args(argv)
    store = open_store(a.local)
    datasets = [x for x in a.datasets.split(",") if x]

    cursor_key = "_status/backfill_cursor.txt"
    if a.datasets != ",".join(DATASETS):  # 只回補部分資料集時用獨立游標，不動全量回補的進度
        cursor_key = f"_status/backfill_cursor_{a.datasets.replace(',', '_')}.txt"
    if a.backfill:
        d0, d1 = (dt.date.fromisoformat(x) for x in a.backfill)
        if a.resume and store.exists(cursor_key):
            d0 = max(d0, dt.date.fromisoformat(store.get(cursor_key).decode().strip()))
            print("從游標繼續：", d0)
        days = [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]
    else:
        if a.dates:
            days = [dt.date.fromisoformat(x.strip()) for x in a.dates.split(",") if x.strip()]
        elif a.date:
            days = [dt.date.fromisoformat(a.date)]
        else:  # 沒指定日期：17:00 前或週末 → 用最近一個已收盤的平日
            now = dt.datetime.now(TZ)
            d = now.date() if now.hour >= 17 else now.date() - dt.timedelta(days=1)
            while d.weekday() >= 5:
                d -= dt.timedelta(days=1)
            days = [d]
    if not a.dates:  # --dates 明列的週六保留：2013–2018 有補班日交易（如 2018-03-31），其餘模式只抓平日
        days = [d for d in days if d.weekday() < 5]
    if not days and a.backfill:
        print("回補已完成（游標已超過結束日），沒有要補的日期")
        return
    if not days:
        print("指定日期是週末，沒有資料可抓", file=sys.stderr)
        sys.exit(1)

    t0, errors, last_ok, warns, failed_days = time.time(), 0, None, [], []
    for d in days:
        if (time.time() - t0) / 60 > a.max_minutes:
            print(f"到達時間上限，停在 {d}（下次從這裡繼續）")
            break
        r = run_day(store, d, datasets, a.force, check_quality=not (a.backfill or a.dates), warnings=warns, retry_empty=a.retry_empty)
        if a.backfill and not any(str(v).startswith("error") for v in r.values()):
            store.put(cursor_key, (d + dt.timedelta(days=1)).isoformat().encode())
        print(d, r, flush=True)
        n_err = sum(1 for v in r.values() if isinstance(v, str) and v.startswith("error"))
        errors += n_err
        if n_err:
            failed_days.append(f"{d} " + ",".join(k for k, v in r.items() if str(v).startswith("error")))
        if any(isinstance(v, int) for v in r.values()):
            last_ok = (d, r)

    if last_ok and not a.backfill and not a.dates:
        store.put("_status/latest.json", json.dumps(
            {"date": last_ok[0].isoformat(), "rows": last_ok[1],
             "updated_at": dt.datetime.now(TZ).isoformat(timespec="seconds")}, ensure_ascii=False).encode("utf-8"))
    if warns:
        msg = "⚠️ 資料品質警示\n" + "\n".join(f"• {w}" for w in warns[:20])
        print(msg)
        store.put(f"_status/quality/{days[-1].isoformat()}.json", json.dumps(warns, ensure_ascii=False).encode("utf-8"))
        try:
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
            from push import send_all
            send_all(msg)
        except Exception as e:
            print("品質警示推播失敗：", e)
    if a.backfill and failed_days:
        # 回補時偶發失敗不讓整個 job 失敗：記到 R2 供之後補抓；失敗天數過半才視為真的壞掉
        key = "_status/backfill_failed.txt"
        old = store.get(key).decode() if store.exists(key) else ""
        store.put(key, (old + "\n".join(failed_days) + "\n").encode())
        print(f"回補有 {len(failed_days)} 天部分失敗，已記錄到 {key}", file=sys.stderr)
        if len(failed_days) > len(days) / 2:
            sys.exit(1)
    elif errors:
        print(f"有 {errors} 個資料集抓取失敗", file=sys.stderr)
        sys.exit(1)
    print(f"完成：處理 {len(days)} 天，最後有資料的日期 {last_ok[0] if last_ok else '無'}")


if __name__ == "__main__":
    main()
