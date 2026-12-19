"""把 R2 datalake 增量同步到本機資料夾，供回測用（只下載新增或有變動的檔案）。

  python tools/sync_lake.py D:/lake            # 同步
  python tools/sync_lake.py D:/lake --dry-run  # 只列出要下載的檔數與大小

需要使用者環境變數 R2_ACCOUNT_ID、R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY、R2_BUCKET（唯讀金鑰即可）。
同步完成後可用：python -m datalake.query --local D:/lake "SELECT ..."
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

# 只同步資料集；dashboard/、_status/ 等不需要
PREFIXES = ["twse_price/", "twse_insti/", "twse_valuation/", "twse_foreign/", "tpex_price/", "tpex_insti/",
            "twse_margin/", "tpex_margin/", "twse_daytrade/", "tpex_daytrade/", "tpex_valuation/", "tpex_foreign/"]
# 參考資料集（datalake.ref）：ref_<name>/
PREFIXES += [f"ref_{x}/" for x in ("exdiv_twse", "exdiv_tpex", "capred_twse", "capred_tpex", "parval_twse", "parval_tpex", "etfsplit_twse",
                                   "disposal_twse", "disposal_tpex", "notice_twse", "notice_tpex", "index_taiex",
                                   "index_taiex_tr", "index_tpex", "revenue", "financials", "basics", "delist")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dest")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    import boto3
    s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
    bucket = os.environ["R2_BUCKET"]
    dest = os.path.abspath(a.dest)
    man_path = os.path.join(dest, "_sync_manifest.json")
    manifest = json.load(open(man_path, encoding="utf-8")) if os.path.exists(man_path) else {}

    todo, total = [], 0
    for pre in PREFIXES:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=pre):
            for o in page.get("Contents", []):
                total += 1
                local = os.path.join(dest, o["Key"])
                if manifest.get(o["Key"]) != o["ETag"] or not os.path.exists(local):
                    todo.append(o)
    size = sum(o["Size"] for o in todo)
    print(f"R2 共 {total} 檔；需下載 {len(todo)} 檔，{size / 1024 / 1024:.1f} MB")
    if a.dry_run:
        return 0

    t0 = time.time()
    for i, o in enumerate(todo, 1):
        local = os.path.join(dest, o["Key"])
        os.makedirs(os.path.dirname(local), exist_ok=True)
        s3.download_file(bucket, o["Key"], local + ".part")
        os.replace(local + ".part", local)
        manifest[o["Key"]] = o["ETag"]
        if i % 200 == 0 or i == len(todo):
            print(f"  {i}/{len(todo)}（{time.time() - t0:.0f} 秒）", flush=True)
            with open(man_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f)
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f)
    print("同步完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
