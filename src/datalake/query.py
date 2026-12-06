"""DuckDB 查詢層：直接以 SQL 查 R2（或本機）上的 Parquet，不必先下載。

  python -m datalake.query "SELECT * FROM price WHERE code='2330' ORDER BY date DESC LIMIT 5"
  python -m datalake.query --local ../lake "SELECT market, count(*) FROM price GROUP BY 1"

Python 內使用：
  from datalake.query import connect
  con = connect()                      # 讀環境變數 R2_*；或 connect(local="../lake")
  con.sql("SELECT ...").df()

原始資料表（欄位為交易所原始中文欄名，皆為字串）：
  twse_price, twse_insti, twse_valuation, twse_foreign, tpex_price, tpex_insti
整理後的 view（數值已轉型）：
  price      date, market, code, name, open, high, low, close, volume
  insti      date, market, code, name, foreign_net, trust_net, dealer_net, total_net   （股數）
  valuation  date, code, name, pe, dividend_yield, pb
  shares     date, code, name, shares, foreign_pct, foreign_limit_pct                  （上市每日發行股數與外資持股）
"""
from __future__ import annotations

import argparse
import os

import duckdb

DATASETS = ["twse_price", "twse_insti", "twse_valuation", "twse_foreign", "tpex_price", "tpex_insti"]


def _num(col: str) -> str:
    return f"TRY_CAST(replace(\"{col}\", ',', '') AS DOUBLE)"


def connect(local: str | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    if local:
        base = local.rstrip("/\\").replace("\\", "/")
    else:
        con.sql("INSTALL httpfs; LOAD httpfs;")
        con.sql(f"""CREATE OR REPLACE SECRET r2 (TYPE R2,
            KEY_ID '{os.environ["R2_ACCESS_KEY_ID"]}', SECRET '{os.environ["R2_SECRET_ACCESS_KEY"]}',
            ACCOUNT_ID '{os.environ["R2_ACCOUNT_ID"]}')""")
        base = f"r2://{os.environ['R2_BUCKET']}"
    # DATALAKE_DAYS=N：只讀涵蓋最近 N 天的年度分區（掃 R2 全部歷史檔很慢）
    recent = os.environ.get("DATALAKE_DAYS")
    years = None
    if recent:
        import datetime as _dt
        y0 = (_dt.date.today() - _dt.timedelta(days=int(recent))).year
        years = list(range(y0, _dt.date.today().year + 1))
    for ds in DATASETS:
        src = (f"'{base}/{ds}/year=*/*.parquet'" if not years else
               "[" + ", ".join(f"'{base}/{ds}/year={y}/*.parquet'" for y in years) + "]")
        try:
            con.sql(f"CREATE OR REPLACE VIEW {ds} AS SELECT * FROM read_parquet({src}, union_by_name=true)")
        except duckdb.Error:  # 例如新年度還沒有檔案：退回讀全部
            con.sql(f"CREATE OR REPLACE VIEW {ds} AS SELECT * FROM read_parquet('{base}/{ds}/year=*/*.parquet', union_by_name=true)")

    con.sql(f"""CREATE OR REPLACE VIEW price AS
        SELECT date, 'TWSE' AS market, "證券代號" AS code, "證券名稱" AS name,
               {_num('開盤價')} AS open, {_num('最高價')} AS high, {_num('最低價')} AS low,
               {_num('收盤價')} AS close, {_num('成交股數')} AS volume
        FROM twse_price
        UNION ALL
        SELECT date, 'TPEx', "代號", "名稱", {_num('開盤')}, {_num('最高')}, {_num('最低')},
               {_num('收盤')}, {_num('成交股數')}
        FROM tpex_price""")
    con.sql(f"""CREATE OR REPLACE VIEW insti AS
        SELECT date, 'TWSE' AS market, "證券代號" AS code, "證券名稱" AS name,
               {_num('外陸資買賣超股數(不含外資自營商)')} AS foreign_net, {_num('投信買賣超股數')} AS trust_net,
               {_num('自營商買賣超股數')} AS dealer_net, {_num('三大法人買賣超股數')} AS total_net
        FROM twse_insti""")
    con.sql(f"""CREATE OR REPLACE VIEW valuation AS
        SELECT date, "證券代號" AS code, "證券名稱" AS name, {_num('本益比')} AS pe,
               {_num('殖利率(%)')} AS dividend_yield, {_num('股價淨值比')} AS pb
        FROM twse_valuation""")
    con.sql(f"""CREATE OR REPLACE VIEW shares AS
        SELECT date, "證券代號" AS code, "證券名稱" AS name, {_num('發行股數')} AS shares,
               {_num('全體外資及陸資持股比率')} AS foreign_pct, {_num('外資及陸資共用法令投資上限比率')} AS foreign_limit_pct
        FROM twse_foreign""")
    return con


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("sql")
    ap.add_argument("--local")
    a = ap.parse_args(argv)
    print(connect(a.local).sql(a.sql))


if __name__ == "__main__":
    main()
