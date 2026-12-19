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
  price      date, market, code, name, open, high, low, close, volume, amount（成交金額，元）, trades（成交筆數）
  insti      date, market, code, name, foreign_net, trust_net, dealer_net, total_net   （股數；上市＋上櫃，
             上櫃取 買賣超股數=外資及陸資(不含外資自營商)、_4=投信、_7=自營商合計）
  valuation  date, code, name, pe, dividend_yield, pb
  shares     date, code, name, shares, foreign_pct, foreign_limit_pct                  （上市每日發行股數與外資持股）
  margin     date, market, code, margin_balance, margin_change, short_balance, short_change   （單位：張）
  daytrade   date, market, code, daytrade_volume（股）, daytrade_buy_amt, daytrade_sell_amt（元）,
             daytrade_ratio（當沖股數 / 當日成交股數 ×100，%）
  margin / daytrade 的原始資料集若尚無檔案，建成同欄位的空 view，不影響其他查詢。
  valuation / shares 另有 market 欄（上櫃取 tpex_valuation / tpex_foreign，有檔才併入）。
參考資料 view（datalake.ref 產生；缺檔則為空 view）：
  corp_events  market, date, code, name, event, close_before, ref_price, adj_ref
               （除權息、減資、面額變更〔上市＋上櫃〕、ETF 分割；adj_ref = 還原用參考價：除權息取「減除股利參考價」
                 ＝只扣現金／股票股利、不含現金增資認購權〔交易所開盤基準也不因現增下調〕，其餘事件 = ref_price）
  adj_factor   market, date, code, event, ratio, ref_ratio, factor   （ratio = adj_ref / close_before；ref_ratio = 交易所參考價 / 前收；
               同一事件跨檔重複只算一次；
               factor = 套用於該日「之前」價格的累積還原係數；依「代號」串接，上櫃轉上市前後連續）
  price_adj    price 全部欄位 + factor, adj_open, adj_high, adj_low, adj_close（向後還原，最新價 = 原價）
               + adj_ret（與同代號上一個有成交日的還原收盤報酬）, adj_suspect, adj_reason：
               adj_suspect = 還原後報酬超過「單日」漲跌幅上限（2015-06-01 前 7%、之後 10%，加 tick 進位容忍；
               現增除權日跌停改以交易所除權參考價計）；
               adj_reason：new_listing（上市〔櫃〕前 5 個交易日，無漲跌幅限制）、multi_day（距上次成交 ≥2 交易日：停牌／無成交
               期間參考價累積變動〔多屬制度內〕，少數為缺減資等事件）、relisted（距上次成交 >60 交易日：
               長期停牌、重新上市或代號重用）、unexplained（相鄰交易日即超限：缺事件或資料錯誤）。回測建議排除 adj_suspect。
  disposal     market, date（公告日）, code, name, start, end, condition
  notice       market, date, code, name, condition
  index_daily  date, index_name（TAIEX / TAIEX_TR / TPEX）, open, high, low, close（報酬指數只有 close）
  revenue      market, ym, date, code, name, rev, rev_lm, rev_ly, rev_cum, rev_cum_ly, industry, avail_date（次月 10 日）
  financials   market, year, quarter, code, name, {revenue,op_income,ni_parent,eps}_{ytd,q}, total_assets, equity_parent, avail_date
  basics       最新一次快照：market, code, name, full_name, industry_code, listing_date, fetch_date
  delist       最新一次快照：market, code, name, delist_date, reason, reason_type（上櫃：轉上市／合併／管理股票…）, fetch_date
               上市：TWSE 終止上市公司（2001 起）；上櫃：TPEx 終止上櫃公司全部年度（1992 起）
"""
from __future__ import annotations

import argparse
import os

import duckdb

DATASETS = ["twse_price", "twse_insti", "twse_valuation", "twse_foreign", "tpex_price", "tpex_insti",
            "twse_margin", "tpex_margin", "twse_daytrade", "tpex_daytrade", "tpex_valuation", "tpex_foreign"]
OPTIONAL = {"twse_margin", "tpex_margin", "twse_daytrade", "tpex_daytrade", "tpex_valuation", "tpex_foreign"}  # 新資料集，可能尚無檔案
# 參考資料集（datalake.ref 產生，ref_<name>/year=*/*.parquet）；缺檔則對應 view 為空
REF = ["exdiv_twse", "exdiv_tpex", "capred_twse", "capred_tpex", "parval_twse", "parval_tpex", "etfsplit_twse",
       "disposal_twse", "disposal_tpex", "notice_twse", "notice_tpex", "index_taiex", "index_taiex_tr", "index_tpex",
       "revenue", "financials", "basics", "delist"]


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
            try:
                con.sql(f"CREATE OR REPLACE VIEW {ds} AS SELECT * FROM read_parquet('{base}/{ds}/year=*/*.parquet', union_by_name=true)")
            except duckdb.Error:
                if ds not in OPTIONAL:
                    raise

    con.sql(f"""CREATE OR REPLACE VIEW price AS
        SELECT date, 'TWSE' AS market, "證券代號" AS code, "證券名稱" AS name,
               {_num('開盤價')} AS open, {_num('最高價')} AS high, {_num('最低價')} AS low,
               {_num('收盤價')} AS close, {_num('成交股數')} AS volume,
               {_num('成交金額')} AS amount, {_num('成交筆數')} AS trades
        FROM twse_price
        UNION ALL
        SELECT date, 'TPEx', "代號", "名稱", {_num('開盤')}, {_num('最高')}, {_num('最低')},
               {_num('收盤')}, {_num('成交股數')}, {_num('成交金額(元)')}, {_num('成交筆數')}
        FROM tpex_price""")
    con.sql(f"""CREATE OR REPLACE VIEW insti AS
        SELECT date, 'TWSE' AS market, "證券代號" AS code, "證券名稱" AS name,
               {_num('外陸資買賣超股數(不含外資自營商)')} AS foreign_net, {_num('投信買賣超股數')} AS trust_net,
               {_num('自營商買賣超股數')} AS dealer_net, {_num('三大法人買賣超股數')} AS total_net
        FROM twse_insti
        UNION ALL
        SELECT date, 'TPEx', "代號", "名稱",
               {_num('買賣超股數')}, {_num('買賣超股數_4')}, {_num('買賣超股數_7')}, {_num('三大法人買賣超股數合計')}
        FROM tpex_insti""")
    tp_val = f"""UNION ALL SELECT date, "股票代號", "公司名稱", {_num('本益比')}, {_num('殖利率(%)')}, {_num('股價淨值比')}, 'TPEx'
        FROM tpex_valuation""" if _has(con, "tpex_valuation") else ""
    con.sql(f"""CREATE OR REPLACE VIEW valuation AS
        SELECT date, "證券代號" AS code, "證券名稱" AS name, {_num('本益比')} AS pe,
               {_num('殖利率(%)')} AS dividend_yield, {_num('股價淨值比')} AS pb, 'TWSE' AS market
        FROM twse_valuation {tp_val}""")
    tp_sh = f"""UNION ALL SELECT date, "代號", "名稱", {_num('發行股數(A)')},
        TRY_CAST(replace(replace("僑外資及陸資持股比率(E=C/A)", '%', ''), ',', '') AS DOUBLE),
        TRY_CAST(replace(replace("法令投資上限比率(F)", '%', ''), ',', '') AS DOUBLE), 'TPEx'
        FROM tpex_foreign""" if _has(con, "tpex_foreign") else ""
    con.sql(f"""CREATE OR REPLACE VIEW shares AS
        SELECT date, "證券代號" AS code, "證券名稱" AS name, {_num('發行股數')} AS shares,
               {_num('全體外資及陸資持股比率')} AS foreign_pct, {_num('外資及陸資共用法令投資上限比率')} AS foreign_limit_pct,
               'TWSE' AS market
        FROM twse_foreign {tp_sh}""")
    _margin_daytrade_views(con)
    _ref_views(con, base)
    return con


def _has(con, name: str) -> bool:
    return bool(con.sql(f"SELECT 1 FROM duckdb_views() WHERE view_name='{name}'").fetchall())


def _margin_daytrade_views(con) -> None:
    """margin（張）與 daytrade（股）整理後 view；原始資料集缺檔時該市場略過，全缺則建空 view。"""
    parts = []
    if _has(con, "twse_margin"):
        parts.append(f"""SELECT date, 'TWSE' AS market, "代號" AS code,
            {_num('今日餘額')} AS margin_balance, {_num('今日餘額')} - {_num('前日餘額')} AS margin_change,
            {_num('今日餘額_2')} AS short_balance, {_num('今日餘額_2')} - {_num('前日餘額_2')} AS short_change
            FROM twse_margin""")
    if _has(con, "tpex_margin"):
        parts.append(f"""SELECT date, 'TPEx', "代號",
            {_num('資餘額')}, {_num('資餘額')} - {_num('前資餘額(張)')},
            {_num('券餘額')}, {_num('券餘額')} - {_num('前券餘額(張)')}
            FROM tpex_margin""")
    if not parts:
        parts.append("""SELECT CAST(NULL AS TIMESTAMP) AS date, CAST(NULL AS VARCHAR) AS market, CAST(NULL AS VARCHAR) AS code,
            CAST(NULL AS DOUBLE) AS margin_balance, CAST(NULL AS DOUBLE) AS margin_change,
            CAST(NULL AS DOUBLE) AS short_balance, CAST(NULL AS DOUBLE) AS short_change WHERE false""")
    con.sql("CREATE OR REPLACE VIEW margin AS " + " UNION ALL ".join(parts))

    parts = []
    for ds, mk in (("twse_daytrade", "TWSE"), ("tpex_daytrade", "TPEx")):
        if _has(con, ds):
            parts.append(f"""SELECT date, '{mk}' AS market, "證券代號" AS code,
                {_num('當日沖銷交易成交股數')} AS daytrade_volume,
                {_num('當日沖銷交易買進成交金額')} AS daytrade_buy_amt, {_num('當日沖銷交易賣出成交金額')} AS daytrade_sell_amt
                FROM {ds}""")
    if not parts:
        parts.append("""SELECT CAST(NULL AS TIMESTAMP) AS date, CAST(NULL AS VARCHAR) AS market, CAST(NULL AS VARCHAR) AS code,
            CAST(NULL AS DOUBLE) AS daytrade_volume, CAST(NULL AS DOUBLE) AS daytrade_buy_amt,
            CAST(NULL AS DOUBLE) AS daytrade_sell_amt WHERE false""")
    con.sql(f"""CREATE OR REPLACE VIEW daytrade AS
        SELECT d.*, round(d.daytrade_volume * 100.0 / nullif(p.volume, 0), 2) AS daytrade_ratio
        FROM ({" UNION ALL ".join(parts)}) d
        LEFT JOIN price p ON p.code = d.code AND p.date = d.date AND p.market = d.market""")


def _cols(con, view: str) -> set[str]:
    return {r[0] for r in con.sql(f"DESCRIBE {view}").fetchall()} if _has(con, view) else set()


def _union(con, name: str, parts: list[str], empty: str) -> None:
    """parts 中來源存在者 UNION ALL；全缺則建空 view（empty 為帶型別的欄位清單）。"""
    ok = [p for ds, p in parts if _has(con, ds)]
    sql = " UNION ALL ".join(ok) if ok else f"SELECT {empty} WHERE false"
    con.sql(f"CREATE OR REPLACE VIEW {name} AS {sql}")


def _ref_views(con, base: str) -> None:
    """參考資料集 view：corp_events、adj_factor、price_adj、disposal、notice、revenue、financials、basics、delist、index_daily。"""
    for ds in REF:
        try:
            con.sql(f"CREATE OR REPLACE VIEW ref_{ds} AS SELECT * FROM read_parquet('{base}/ref_{ds}/year=*/*.parquet', union_by_name=true)")
        except duckdb.Error:
            pass
    T, V, D = "CAST(NULL AS TIMESTAMP)", "CAST(NULL AS VARCHAR)", "CAST(NULL AS DOUBLE)"
    ev = "SELECT market, date, code, name, event, close_before, ref_price, {} AS adj_ref FROM ref_{}"
    div_ref = "coalesce(TRY_CAST(replace(\"減除股利參考價\", ',', '') AS DOUBLE), ref_price)"
    _union(con, "corp_events", [(f"ref_{x}", ev.format(div_ref if x.startswith("exdiv") else "ref_price", x)) for x in
                                ("exdiv_twse", "exdiv_tpex", "capred_twse", "capred_tpex", "parval_twse", "parval_tpex",
                                 "etfsplit_twse")],
           f"{V} AS market, {T} AS date, {V} AS code, {V} AS name, {V} AS event, {D} AS close_before, {D} AS ref_price, "
           f"{D} AS adj_ref")
    # 還原因子：每個事件 ratio = adj_ref / 前收（同一事件在不同期別檔或改名後重複出現，去重時不看 name／market）；
    # factor = 該事件（含）之後所有事件 ratio 連乘，套用在事件日「之前」的價格；依代號串接（上櫃轉上市沿用同代號）
    con.sql("""CREATE OR REPLACE VIEW adj_factor AS
        WITH d AS (
            SELECT code, date, event, close_before, adj_ref, min(market) AS market, min(ref_price) AS ref_price
            FROM corp_events
            WHERE close_before > 0 AND adj_ref > 0 AND adj_ref / close_before BETWEEN 0.01 AND 100
            GROUP BY 1, 2, 3, 4, 5),
        e AS (
            SELECT min(market) AS market, date, code, string_agg(DISTINCT event, ',') AS event,
                   exp(sum(ln(adj_ref / close_before))) AS ratio,
                   exp(sum(ln(coalesce(ref_price, adj_ref) / close_before))) AS ref_ratio
            FROM d GROUP BY date, code)
        SELECT *, exp(sum(ln(ratio)) OVER (PARTITION BY code ORDER BY date DESC
                                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)) AS factor
        FROM e""")
    # 異常旗標：與上一個有成交日比較還原收盤；k = 中間經過的交易日數（以全市場交易日曆計）
    con.sql("""CREATE OR REPLACE VIEW price_adj AS
        WITH cal AS (SELECT date, row_number() OVER (ORDER BY date) AS i FROM (SELECT DISTINCT date FROM price)),
        b AS (
            SELECT p.*, coalesce(f.factor, 1.0) AS factor, c.i AS _i,
                   least(coalesce(g.ref_ratio / g.ratio, 1.0), 1.0) AS _xr
            FROM price p ASOF LEFT JOIN adj_factor f ON p.code = f.code AND f.date > p.date
            LEFT JOIN cal c ON c.date = p.date
            LEFT JOIN adj_factor g ON g.code = p.code AND g.date = p.date),
        w AS (
            SELECT *, CASE WHEN close > 0 THEN close * factor END AS _ac,
                   last_value(CASE WHEN close > 0 THEN close * factor END IGNORE NULLS) OVER pw AS _pac,
                   last_value(CASE WHEN close > 0 THEN close END IGNORE NULLS) OVER pw AS _pc,
                   last_value(CASE WHEN close > 0 THEN _i END IGNORE NULLS) OVER pw AS _pi,
                   min(_i) OVER (PARTITION BY code) AS _i0
            FROM b
            WINDOW pw AS (PARTITION BY code ORDER BY date ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)),
        r AS (
            SELECT *, _ac / _pac - 1 AS adj_ret, _i - _pi AS _k,
                   CASE WHEN date < DATE '2015-06-01' THEN 0.07 ELSE 0.10 END AS _lim,
                   0.005 + 0.01 / _pc AS _tol
            FROM w),
        o AS (  -- 現增除權日：跌停以含認購權的除權參考價計（_xr = ref_ratio / ratio ≤ 1），漲停仍以開盤基準計
            SELECT *, adj_ret > _lim + _tol OR adj_ret < (1 - _lim) * _xr - 1 - _tol AS _out FROM r)
        SELECT * EXCLUDE (_i, _ac, _pac, _pc, _pi, _i0, _k, _lim, _tol, _xr, _out),
               open * factor AS adj_open, high * factor AS adj_high, low * factor AS adj_low, close * factor AS adj_close,
               coalesce(_out, false) AS adj_suspect,
               CASE WHEN _out THEN
                   CASE WHEN _i - _i0 < 5 AND _i0 > 5 THEN 'new_listing'
                        WHEN _k > 60 THEN 'relisted'
                        WHEN _k >= 2 THEN 'multi_day'
                        ELSE 'unexplained' END END AS adj_reason
        FROM o""")
    _union(con, "disposal", [(f"ref_{x}", f"SELECT market, date, code, name, start, \"end\", condition FROM ref_{x}")
                             for x in ("disposal_twse", "disposal_tpex")],
           f"{V} AS market, {T} AS date, {V} AS code, {V} AS name, {T} AS start, {T} AS \"end\", {V} AS condition")
    _union(con, "notice", [(f"ref_{x}", f"SELECT market, date, code, name, condition FROM ref_{x}")
                           for x in ("notice_twse", "notice_tpex")],
           f"{V} AS market, {T} AS date, {V} AS code, {V} AS name, {V} AS condition")
    _union(con, "index_daily", [(f"ref_{x}", f"SELECT date, index_name, open, high, low, close FROM ref_{x} WHERE date IS NOT NULL")
                                for x in ("index_taiex", "index_taiex_tr", "index_tpex")],
           f"{T} AS date, {V} AS index_name, {D} AS open, {D} AS high, {D} AS low, {D} AS close")
    _union(con, "revenue", [("ref_revenue", """SELECT market, ym, date, code, name, rev, rev_lm, rev_ly, rev_cum, rev_cum_ly,
                                   industry, avail_date FROM ref_revenue""")],
           f"{V} AS market, {V} AS ym, {T} AS date, {V} AS code, {V} AS name, {D} AS rev, {D} AS rev_lm, {D} AS rev_ly, "
           f"{D} AS rev_cum, {D} AS rev_cum_ly, {V} AS industry, {T} AS avail_date")
    # 季報：*_ytd 為年初累計（原值）；*_q 為單季（Q1 = 累計，其餘 = 本季累計 − 上季累計，上季缺則為 NULL）
    _union(con, "financials_raw", [("ref_financials", """SELECT market, year, quarter, code, name, revenue, op_income, ni_parent, eps,
                                          total_assets, equity_parent, avail_date FROM ref_financials""")],
           f"{V} AS market, CAST(NULL AS BIGINT) AS year, CAST(NULL AS BIGINT) AS quarter, {V} AS code, {V} AS name, "
           f"{D} AS revenue, {D} AS op_income, {D} AS ni_parent, {D} AS eps, {D} AS total_assets, {D} AS equity_parent, {T} AS avail_date")
    q = ", ".join(f"""{c} AS {c}_ytd, CASE WHEN quarter = 1 THEN {c}
            WHEN lag(quarter) OVER w = quarter - 1 THEN {c} - lag({c}) OVER w END AS {c}_q"""
                  for c in ("revenue", "op_income", "ni_parent", "eps"))
    con.sql(f"""CREATE OR REPLACE VIEW financials AS
        SELECT market, year, quarter, code, name, {q}, total_assets, equity_parent, avail_date
        FROM financials_raw
        WINDOW w AS (PARTITION BY market, code, year ORDER BY quarter)""")
    _union(con, "basics", [("ref_basics", """SELECT market, code, name, full_name, industry_code, listing_date, fetch_date
                                FROM ref_basics WHERE fetch_date = (SELECT max(fetch_date) FROM ref_basics)""")],
           f"{V} AS market, {V} AS code, {V} AS name, {V} AS full_name, {V} AS industry_code, {T} AS listing_date, {T} AS fetch_date")
    _union(con, "delist", [("ref_delist", f"""SELECT market, code, name, delist_date, reason,
                                {'reason_type' if _cols(con, 'ref_delist') >= {'reason_type'} else 'CAST(NULL AS VARCHAR)'} AS reason_type, fetch_date
                                FROM ref_delist WHERE fetch_date = (SELECT max(fetch_date) FROM ref_delist)""")],
           f"{V} AS market, {V} AS code, {V} AS name, {T} AS delist_date, {V} AS reason, {V} AS reason_type, {T} AS fetch_date")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("sql")
    ap.add_argument("--local")
    a = ap.parse_args(argv)
    print(connect(a.local).sql(a.sql))


if __name__ == "__main__":
    main()
