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
    "rankings_twse": lambda st: analytics.rankings(st, "twse", 100),  # 多存一些，後端排除 ETF 後仍有 30 筆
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
                   i.foreign_net, i.trust_net, i.dealer_net, i.total_net,
                   m.margin_balance, m.margin_change, m.short_balance, m.short_change,   -- 張
                   t.daytrade_volume, t.daytrade_ratio                                   -- 股、%
            FROM price p LEFT JOIN insti i ON i.code=p.code AND i.date=p.date AND i.market=p.market
            LEFT JOIN margin m ON m.code=p.code AND m.date=p.date AND m.market=p.market
            LEFT JOIN daytrade t ON t.code=p.code AND t.date=p.date AND t.market=p.market
            WHERE p.date >= CAST('{since}' AS DATE)
            ORDER BY p.code, p.date) TO '{path}' (FORMAT PARQUET, COMPRESSION ZSTD)""")
    with open(path, "rb") as f:
        blob.put("dashboard/recent.parquet", f.read())
    print(f"✓ recent.parquet since {since}, {os.path.getsize(path)//1024} KB")


def export_pe_history(st, blob) -> None:
    """近 13 個月每月最後一個交易日的收盤與本益比（只有上市股有 valuation），供 /api/stock-pe-history。"""
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "pe_history.parquet").replace("\\", "/")
    with st._lock:
        st._connect().execute(f"""COPY (
            WITH v AS (
                SELECT CAST(date AS DATE) AS d, code, pe FROM valuation
                WHERE CAST(date AS DATE) >= current_date - INTERVAL 400 DAY AND pe IS NOT NULL AND pe > 0),
            last AS (SELECT strftime(d, '%Y/%m') AS ym, max(d) AS d FROM v GROUP BY 1)
            SELECT l.ym, v.code, p.close, round(p.close / v.pe, 2) AS ttm_eps, v.pe
            FROM last l JOIN v ON v.d = l.d
            JOIN price p ON p.code = v.code AND CAST(p.date AS DATE) = l.d AND p.market = 'TWSE'
            WHERE p.close IS NOT NULL
            ORDER BY v.code, l.ym) TO '{path}' (FORMAT PARQUET, COMPRESSION ZSTD)""")
    with open(path, "rb") as f:
        blob.put("dashboard/pe_history.parquet", f.read())
    print(f"✓ pe_history.parquet, {os.path.getsize(path)//1024} KB")


def export_etf_holdings(blob) -> None:
    """repo 的 data/constituents/<code>_latest.csv → dashboard/etf_holdings.json（Cloud Run 映像不含 data/）。"""
    import csv
    import glob
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "constituents"))
    out = {}
    for p in glob.glob(os.path.join(base, "*_latest.csv")):
        code = os.path.basename(p).split("_")[0]
        with open(p, encoding="utf-8-sig") as f:
            rows = [{"code": r["code"], "name": r["name"]} for r in csv.DictReader(f)]
        date = ""
        jp = p[:-4] + ".json"
        if os.path.exists(jp):
            with open(jp, encoding="utf-8") as f:
                date = json.load(f).get("date", "")
        out[code] = {"date": date, "rows": rows}
    blob.put("dashboard/etf_holdings.json", json.dumps(out, ensure_ascii=False).encode("utf-8"))
    print(f"✓ etf_holdings {sorted(out)}")


HIST_BACKFILL = int(os.environ.get("MARKET_HIST_BACKFILL", "120"))  # 第一次回補的交易日數
HIST_KEEP = 250


def export_market_history(blob) -> None:
    """大盤三大法人／融資金額逐日歷史 → dashboard/market_{insti,margin}_{twse,tpex}.json（億元）。
    讀 R2 上舊檔，只補缺的交易日（第一次回補 HIST_BACKFILL 日）；TWSE、TPEx 兩主機並行，各自節流。"""
    import asyncio
    import datetime as dt
    from app import market_impl

    market_impl.GAP.update({"twse": 2.0, "tpex": 1.2})

    def load(name):
        try:
            return {r["date"]: r for r in json.loads(blob.get(f"dashboard/{name}.json")).get("days", [])}
        except Exception:
            return {}

    async def one(m):
        tdays = await market_impl.trading_days(m, HIST_BACKFILL)
        if not tdays:
            raise RuntimeError(f"{m} 取不到交易日曆")
        for kind in ("insti", "margin"):
            name = f"market_{kind}_{m}"
            old = load(name)
            todo = [d for d in tdays if market_impl._iso(d) not in old]
            new = await market_impl.history_days(kind, m, todo)
            for r in new:
                old[r["date"]] = r
            days = [old[k] for k in sorted(old)][-HIST_KEEP:]
            now = dt.datetime.now(market_impl.TZ).strftime("%Y-%m-%d %H:%M")
            blob.put(f"dashboard/{name}.json", json.dumps(
                {"market": m, "count": len(days), "updated": now, "days": days}, ensure_ascii=False).encode("utf-8"))
            print(f"✓ {name}: +{len(new)}/{len(todo)} 缺日，共 {len(days)} 日，最新 {days[-1]['date'] if days else '-'}")

    async def run():
        res = await asyncio.gather(one("twse"), one("tpex"), return_exceptions=True)
        errs = [r for r in res if isinstance(r, Exception)]
        if errs:
            raise RuntimeError("; ".join(map(repr, errs)))

    asyncio.run(run())


def main() -> int:
    os.environ["DATALAKE_MODE"] = "full"  # 預算一律讀完整 datalake
    os.environ.setdefault("DATALAKE_DAYS", "450")  # 只讀近 450 天所在年度（本益比要 400 天、近一年價量）
    st = DatalakeStore()
    blob = open_blob_store()
    failed = []
    try:
        export_recent(st, blob)
    except Exception as e:
        failed.append("recent")
        print(f"✗ recent: {e}", file=sys.stderr)
    for name, fn in (("pe_history", lambda: export_pe_history(st, blob)), ("etf_holdings", lambda: export_etf_holdings(blob)),
                     ("market_history", lambda: export_market_history(blob)),
                     ("futures_history", lambda: __import__("precompute_futures").run(st, blob)),
                     ("active_etf", lambda: __import__("precompute_active_etf").run(st, blob)),
                     # 總經分頁：各自獨立，單項失敗不影響其他（後端沿用上次 JSON）
                     ("macro_yields", lambda: __import__("precompute_macro_yields").run(st, blob)),
                     ("macro_vol", lambda: __import__("precompute_macro_vol").run(st, blob)),
                     ("macro_energy", lambda: __import__("precompute_macro_energy").run(st, blob)),
                     ("macro_erp", lambda: __import__("precompute_macro_erp").run(st, blob))):
        try:
            fn()
        except Exception as e:
            failed.append(name)
            print(f"✗ {name}: {e}", file=sys.stderr)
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
