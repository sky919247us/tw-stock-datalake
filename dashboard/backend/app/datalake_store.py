"""以本 repo 的 R2 datalake（DuckDB 查 Parquet）實作 Store 的日線／籌碼部分。

需要環境變數 R2_ACCOUNT_ID、R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY、R2_BUCKET；
或設 DATALAKE_LOCAL=<本機 lake 目錄> 改讀本機 Parquet。
融資融券（margin/short，張）與當沖（day_trading，張）來自 margin / daytrade view；無資料回 None。
"""
from __future__ import annotations

import os
import sys
import threading
from typing import Any

from .db import MemoryStore

_REPO_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))
if _REPO_SRC not in sys.path:
    sys.path.insert(0, _REPO_SRC)


def open_blob_store():
    from datalake.store import open_store
    return open_store(os.environ.get("DATALAKE_LOCAL") or None)


def available() -> bool:
    return bool(os.environ.get("DATALAKE_LOCAL") or os.environ.get("R2_BUCKET"))


class DatalakeStore(MemoryStore):
    """快取、自選股、後台沿用記憶體；歷史資料改查 datalake。"""

    def __init__(self) -> None:
        super().__init__()
        self._blob = None
        self._con = None  # 延遲到第一次查詢才連線：建 view 要掃 R2 上所有 Parquet 結構，放在啟動會讓 Cloud Run 逾時
        self._lock = threading.Lock()  # DuckDB 連線非執行緒安全

    def _connect(self):
        if self._con is None:
            if os.environ.get("DATALAKE_MODE", "recent") == "recent" and self._load_recent():
                pass
            else:
                from datalake.query import connect
                self._con = connect(os.environ.get("DATALAKE_LOCAL") or None)
            self._con.sql("""CREATE OR REPLACE TEMP VIEW _tradedays AS
                SELECT DISTINCT date FROM price WHERE market='TWSE'""")
        return self._con

    def _load_recent(self) -> bool:
        """下載盤後產生的 dashboard/recent.parquet（近一年全市場價量＋法人，單一小檔），
        於本機 DuckDB 查詢。直接查 R2 全部歷史檔太慢（每次要讀上千個檔的結構）。"""
        import tempfile
        import duckdb
        try:
            if self._blob is None:
                self._blob = open_blob_store()
            data = self._blob.get("dashboard/recent.parquet")
        except Exception:
            return False
        path = os.path.join(tempfile.gettempdir(), "dashboard_recent.parquet")
        with open(path, "wb") as f:
            f.write(data)
        con = duckdb.connect()
        p = path.replace("\\", "/")
        con.sql(f"CREATE TABLE recent AS SELECT * FROM read_parquet('{p}')")
        con.sql("""CREATE VIEW price AS SELECT date, market, code, name, open, high, low, close, volume FROM recent""")
        con.sql("""CREATE VIEW insti AS SELECT date, market, code, name, foreign_net, trust_net, dealer_net, total_net
                   FROM recent WHERE total_net IS NOT NULL""")
        cols = {r[0] for r in con.sql("DESCRIBE recent").fetchall()}
        if "margin_change" in cols:
            con.sql("""CREATE VIEW margin AS SELECT date, market, code, margin_balance, margin_change,
                       short_balance, short_change FROM recent WHERE margin_balance IS NOT NULL""")
            con.sql("""CREATE VIEW daytrade AS SELECT date, market, code, daytrade_volume, daytrade_ratio
                       FROM recent WHERE daytrade_volume IS NOT NULL""")
        else:  # 舊版 recent.parquet 無融資券／當沖欄位
            con.sql("""CREATE VIEW margin AS SELECT CAST(NULL AS TIMESTAMP) AS date, '' AS market, '' AS code,
                       NULL::DOUBLE AS margin_balance, NULL::DOUBLE AS margin_change,
                       NULL::DOUBLE AS short_balance, NULL::DOUBLE AS short_change WHERE false""")
            con.sql("""CREATE VIEW daytrade AS SELECT CAST(NULL AS TIMESTAMP) AS date, '' AS market, '' AS code,
                       NULL::DOUBLE AS daytrade_volume, NULL::DOUBLE AS daytrade_ratio WHERE false""")
        self._con = con
        return True

    def precomputed(self, name: str) -> dict[str, Any] | None:
        """讀盤後預算好的 dashboard/<name>.json；不存在回 None。"""
        import json
        try:
            if self._blob is None:
                self._blob = open_blob_store()
            return json.loads(self._blob.get(f"dashboard/{name}.json"))
        except Exception:
            return None

    def aux_sql(self, name: str, q: str, params: list | None = None) -> list[dict[str, Any]]:
        """查盤後預算的 dashboard/<name>.parquet（首次使用時下載並建成同名資料表，之後每 6 小時重載）。"""
        import tempfile
        import time
        loaded = getattr(self, "_aux_loaded", {})
        self._aux_loaded = loaded
        if time.time() - loaded.get(name, 0) > 6 * 3600:
            if self._blob is None:
                self._blob = open_blob_store()
            data = self._blob.get(f"dashboard/{name}.parquet")
            path = os.path.join(tempfile.gettempdir(), f"dashboard_{name}.parquet")
            with open(path, "wb") as f:
                f.write(data)
            with self._lock:
                self._connect().execute(
                    f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_parquet('{path.replace(chr(92), '/')}')")
            loaded[name] = time.time()
        return self.sql(q, params)

    def sql(self, q: str, params: list | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rel = self._connect().execute(q, params or [])
            cols = [d[0] for d in rel.description]
            return [dict(zip(cols, r)) for r in rel.fetchall()]

    def recent_dates(self, n: int) -> list[str]:
        rows = self.sql("SELECT date FROM _tradedays ORDER BY date DESC LIMIT ?", [n])
        return sorted(str(r["date"]) for r in rows)

    # ---- 個股 ----------------------------------------------------------
    def daily_prices(self, code: str, days: int) -> list[dict[str, Any]]:
        rows = self.sql("""SELECT strftime(CAST(date AS DATE), '%Y-%m-%d') AS date, open, high, low, close,
                   round(volume/1000) AS volume
            FROM price WHERE code=? AND close IS NOT NULL ORDER BY date DESC LIMIT ?""", [code, days])
        return rows[::-1]

    def daily_chips(self, code: str, days: int) -> list[dict[str, Any]]:
        rows = self.sql("""SELECT strftime(CAST(p.date AS DATE), '%Y-%m-%d') AS date,
                   round(i.foreign_net/1000) AS "foreign", round(i.trust_net/1000) AS trust,
                   round(i.dealer_net/1000) AS dealer, round(i.total_net/1000) AS total,
                   m.margin_change AS margin, m.short_change AS short,           -- 張
                   round(t.daytrade_volume/1000) AS day_trading, p.close          -- 當沖成交張數（前端單位：張）
            FROM price p LEFT JOIN insti i ON i.code=p.code AND i.date=p.date AND i.market=p.market
            LEFT JOIN margin m ON m.code=p.code AND m.date=p.date AND m.market=p.market
            LEFT JOIN daytrade t ON t.code=p.code AND t.date=p.date AND t.market=p.market
            WHERE p.code=? AND p.close IS NOT NULL ORDER BY p.date DESC LIMIT ?""", [code, days])
        return rows[::-1]

    def stock_meta(self, code: str) -> dict[str, Any] | None:
        rows = self.sql("SELECT name, market FROM price WHERE code=? ORDER BY date DESC LIMIT 1", [code])
        return rows[0] if rows else None
