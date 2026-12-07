"""台灣股權風險溢價（每日隱含 ERP）→ dashboard/macro_erp.json（/api/macro/erp）。

  隱含 ERP = 上市大盤盈餘殖利率 − 台灣 10 年期公債殖利率
  盈餘殖利率 = Σ盈餘 / Σ市值（只計本益比 > 0 的上市股，即市值加權調和本益比的倒數）
              市值 = 收盤價 × 發行股數；盈餘 = 市值 / 本益比
     歷史：datalake 的 valuation（BWIBBU）、shares（MI_QFIIS）、price（TWSE）三個 view。
     當日補值：證交所 rwd BWIBBU_d（含收盤價、本益比）＋ MI_QFIIS（發行股數），各 1 次請求。
  台灣 10Y：櫃買中心「公債殖利率曲線」每日 XLS（bond/govDaily2 列檔、/storage/... 下載），取 10 年期指標公債
            （等殖成交系統成交量加權殖利率）。
  年度基準：Damodaran ctryprem.xlsx（台灣國家風險溢價、總 ERP），以 Last-Modified 判斷是否更新。
  對照：美國 10Y（財政部 CSV）。

增量：
  dashboard/macro_erp_eq.json   {days: {date: [盈餘殖利率%, 本益比, 市值覆蓋率%, 檔數]}, backfilled_since}
  dashboard/macro_tw10y.json    {days: {date: 殖利率%}, months_done: [YYYYMM]}
  dashboard/macro_damodaran.json
  首次（或 backfilled_since 不足 3 年）另開一條只讀 3 個資料集、近 MACRO_ERP_DAYS（預設 1100）天的 DuckDB 連線回補；
  之後只用 precompute 主連線補新的交易日，不拖慢整體。
"""
from __future__ import annotations

import datetime as dt
import io
import os
import time

import httpx

from precompute_macro_common import UA, http_get, load_json, now_tw, pct_rank, put_json, treasury

ERP_DAYS = int(os.environ.get("MACRO_ERP_DAYS", "1100"))
TW10Y_MAX = int(os.environ.get("MACRO_TW10Y_MAX", "250"))  # 每次最多下載幾個櫃買日檔（首次回補分次完成）
TPEX = "https://www.tpex.org.tw"
TWSE = "https://www.twse.com.tw/rwd/zh"
DAMO = "https://pages.stern.nyu.edu/~adamodar/pc/datasets/ctryprem.xlsx"
K_EQ, K_TW, K_DAMO, K_OUT = ("dashboard/macro_erp_eq.json", "dashboard/macro_tw10y.json",
                             "dashboard/macro_damodaran.json", "dashboard/macro_erp.json")


# ================================================================ 盈餘殖利率
def _eq_sql(after: str) -> str:
    return f"""
    WITH v AS (SELECT CAST(date AS DATE) d, code, pe FROM valuation WHERE CAST(date AS DATE) > DATE '{after}'),
         s AS (SELECT CAST(date AS DATE) d, code, shares FROM shares WHERE CAST(date AS DATE) > DATE '{after}' AND shares > 0),
         p AS (SELECT CAST(date AS DATE) d, code, close FROM price
               WHERE market = 'TWSE' AND CAST(date AS DATE) > DATE '{after}' AND close > 0)
    SELECT strftime(p.d, '%Y-%m-%d') AS d,
           sum(p.close * s.shares) AS mv_all,
           sum(CASE WHEN v.pe > 0 THEN p.close * s.shares END) AS mv_pos,
           sum(CASE WHEN v.pe > 0 THEN p.close * s.shares / v.pe END) AS earn,
           count(CASE WHEN v.pe > 0 THEN 1 END) AS n
    FROM p JOIN s ON s.d = p.d AND s.code = p.code JOIN v ON v.d = p.d AND v.code = p.code
    GROUP BY 1 HAVING earn > 0 ORDER BY 1"""


def _row(mv_all, mv_pos, earn, n) -> list:
    return [round(earn / mv_pos * 100, 4), round(mv_pos / earn, 2), round(mv_pos / mv_all * 100, 1), int(n)]


def _minimal_con(days: int):
    """只建 valuation/shares/price(TWSE) 三個 view、只讀近 days 天所在年度的分區。"""
    import duckdb
    from datalake.query import _num
    con = duckdb.connect()
    local = os.environ.get("DATALAKE_LOCAL")
    if local:
        base = local.rstrip("/\\").replace("\\", "/")
    else:
        con.sql("INSTALL httpfs; LOAD httpfs;")
        con.sql(f"""CREATE OR REPLACE SECRET r2 (TYPE R2, KEY_ID '{os.environ["R2_ACCESS_KEY_ID"]}',
            SECRET '{os.environ["R2_SECRET_ACCESS_KEY"]}', ACCOUNT_ID '{os.environ["R2_ACCOUNT_ID"]}')""")
        base = f"r2://{os.environ['R2_BUCKET']}"
    y0 = (dt.date.today() - dt.timedelta(days=days)).year
    years = range(y0, dt.date.today().year + 1)
    for ds in ("twse_price", "twse_valuation", "twse_foreign"):
        src = "[" + ", ".join(f"'{base}/{ds}/year={y}/*.parquet'" for y in years) + "]"
        try:
            con.sql(f"CREATE OR REPLACE VIEW {ds} AS SELECT * FROM read_parquet({src}, union_by_name=true)")
        except duckdb.Error:  # 例如新年度尚無檔案：退回讀全部年度
            con.sql(f"CREATE OR REPLACE VIEW {ds} AS SELECT * FROM read_parquet('{base}/{ds}/year=*/*.parquet', union_by_name=true)")
    con.sql(f"""CREATE VIEW price AS SELECT date, 'TWSE' AS market, "證券代號" AS code, {_num('收盤價')} AS close FROM twse_price""")
    con.sql(f"""CREATE VIEW valuation AS SELECT date, "證券代號" AS code, {_num('本益比')} AS pe FROM twse_valuation""")
    con.sql(f"""CREATE VIEW shares AS SELECT date, "證券代號" AS code, {_num('發行股數')} AS shares FROM twse_foreign""")
    return con


def _query(con, after: str, lock=None) -> dict[str, list]:
    if lock:
        with lock:
            rows = con.execute(_eq_sql(after)).fetchall()
    else:
        rows = con.execute(_eq_sql(after)).fetchall()
    return {d: _row(a, b, c, n) for d, a, b, c, n in rows}


def _f(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return None


def _live_today() -> tuple[str, list] | None:
    """證交所官方當日資料計算最新一日（datalake 尚未有當日時補上）。"""
    bw = http_get(f"{TWSE}/afterTrading/BWIBBU_d", params={"selectType": "ALL", "response": "json"}).json()
    if bw.get("stat") != "OK":
        return None
    d = bw["date"]
    time.sleep(2)
    qf = http_get(f"{TWSE}/fund/MI_QFIIS", params={"date": d, "selectType": "ALLBUT0999", "response": "json"}).json()
    if qf.get("stat") != "OK":
        return None
    sh = {r[0].strip(): _f(r[3]) for r in qf["data"]}
    mv_all = mv_pos = earn = 0.0
    n = 0
    for r in bw["data"]:  # 證券代號, 名稱, 收盤價, 殖利率, 股利年度, 本益比, 股價淨值比, 財報年/季
        code, close, pe = r[0].strip(), _f(r[2]), _f(r[5])
        s = sh.get(code)
        if not close or not s:
            continue
        mv = close * s
        mv_all += mv
        if pe and pe > 0:
            mv_pos += mv
            earn += mv / pe
            n += 1
    if earn <= 0:
        return None
    return f"{d[:4]}-{d[4:6]}-{d[6:]}", _row(mv_all, mv_pos, earn, n)


def equity(st, blob) -> tuple[dict, str]:
    h = load_json(blob, K_EQ) or {"days": {}, "backfilled_since": ""}
    days = h["days"]
    target = (dt.date.today() - dt.timedelta(days=ERP_DAYS)).isoformat()
    notes = []
    if not h.get("backfilled_since") or h["backfilled_since"] > target:
        try:
            got = _query(_minimal_con(ERP_DAYS), target)
            days.update(got)
            if got:
                h["backfilled_since"] = target
            notes.append(f"回補 {len(got)} 日")
        except Exception as e:
            notes.append(f"回補失敗 {e!r}")
    if st is not None:
        try:
            after = max(days) if days else target
            got = _query(st._connect(), after, st._lock)
            days.update(got)
            notes.append(f"增量 {len(got)} 日")
        except Exception as e:
            notes.append(f"增量失敗 {e!r}")
    try:
        live = _live_today()
        if live and live[0] not in days:
            days[live[0]] = live[1]
            notes.append(f"證交所當日補 {live[0]}")
    except Exception as e:
        notes.append(f"證交所當日失敗 {e!r}")
    h["days"] = {k: days[k] for k in sorted(days) if k >= target}
    put_json(blob, K_EQ, h)
    return h["days"], "；".join(notes)


# ================================================================ 台灣 10Y（櫃買中心）
def _tw10y_from_xls(content: bytes) -> float | None:
    import xlrd
    sh = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
    for r in range(sh.nrows):
        row = sh.row_values(r)
        if len(row) > 2 and str(row[1]).strip().startswith("10") and isinstance(row[2], float):
            return row[2]
    return None


def tw10y(blob) -> tuple[dict, str]:
    h = load_json(blob, K_TW) or {"days": {}, "months_done": []}
    days, done = h["days"], set(h.get("months_done", []))
    today = dt.date.today()
    months, y, m = [], today.year, today.month
    for _ in range(ERP_DAYS // 30 + 2):
        months.append(f"{y}{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    fetched = 0
    cur_ym = today.strftime("%Y%m")
    for ym in months:  # 由新到舊
        if ym in done:
            continue
        try:
            r = httpx.post(f"{TPEX}/www/zh-tw/bond/govDaily2", headers={"User-Agent": UA}, timeout=60,
                           data={"fileCode": "Curve", "date": f"{ym[:4]}/{ym[4:]}/01", "response": "json"})
            lst = r.json()["tables"][0]["data"]
        except Exception as e:
            print(f"  櫃買 {ym} 列檔失敗: {e!r}")
            continue
        time.sleep(0.6)
        complete = True
        for roc, xls, _ in lst:
            yy, mm, dd = roc.split("/")
            d = f"{int(yy) + 1911}-{mm}-{dd}"
            if d in days:
                continue
            if fetched >= TW10Y_MAX:
                complete = False
                break
            try:
                v = _tw10y_from_xls(http_get(TPEX + xls, retries=1).content)
                fetched += 1
                if v is not None:
                    days[d] = v
            except Exception as e:
                complete = False
                print(f"  櫃買 {d} 下載失敗: {e!r}")
            time.sleep(0.6)
        if complete and ym < cur_ym and lst:
            done.add(ym)
        put_json(blob, K_TW, {"days": {k: days[k] for k in sorted(days)}, "months_done": sorted(done)})  # 逐月存檔，中斷可續
        if fetched >= TW10Y_MAX:
            break
    h = {"days": {k: days[k] for k in sorted(days)}, "months_done": sorted(done)}
    put_json(blob, K_TW, h)
    return h["days"], f"本次下載 {fetched} 日檔"


# ================================================================ Damodaran
def damodaran(blob) -> dict | None:
    old = load_json(blob, K_DAMO)
    try:
        lm = httpx.head(DAMO, headers={"User-Agent": UA}, timeout=60, follow_redirects=True).headers.get("Last-Modified", "")
    except Exception as e:
        print(f"  Damodaran HEAD 失敗: {e!r}")
        return old
    if old and old.get("last_modified") == lm:
        old["checked"] = now_tw()
        put_json(blob, K_DAMO, old)
        return old
    import warnings
    import openpyxl
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(io.BytesIO(http_get(DAMO).content), read_only=True, data_only=True)
    ws = wb["ERPs by country"]
    out = {"last_modified": lm, "checked": now_tw(), "source": DAMO}
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 1 and row[1] is not None:
            out["update_date"] = row[1].date().isoformat() if hasattr(row[1], "date") else str(row[1])
            out["update_note"] = str(row[2] or "")
        elif i == 2:
            out["mature_erp"] = row[4]
        elif i == 3:
            out["us_erp"] = row[4]
        elif row and row[0] in ("Taiwan", "United States"):
            k = "tw" if row[0] == "Taiwan" else "us"
            out[k] = {"rating": row[2], "default_spread": row[3], "total_erp": row[4], "crp": row[5]}
    if "tw" not in out:
        raise RuntimeError("Damodaran 檔案中找不到 Taiwan")
    put_json(blob, K_DAMO, out)
    return out


# ================================================================ 組合
def _ffill(src: dict, dates: list[str], max_gap: int = 7) -> dict:
    keys = sorted(src)
    out, j, last = {}, 0, None
    for d in dates:
        while j < len(keys) and keys[j] <= d:
            last = keys[j]
            j += 1
        if last and (dt.date.fromisoformat(d) - dt.date.fromisoformat(last)).days <= max_gap:
            out[d] = src[last]
    return out


def build(st, blob) -> dict:
    eq, n_eq = equity(st, blob)
    tw, n_tw = tw10y(blob)
    try:
        damo = damodaran(blob)
    except Exception as e:
        print(f"  Damodaran 失敗: {e!r}")
        damo = load_json(blob, K_DAMO)
    y = dt.date.today().year
    _, us = treasury("daily_treasury_yield_curve", [y - 3, y - 2, y - 1, y])
    us10 = {d: v["10 Yr"] for d, v in us.items() if "10 Yr" in v}
    dates = sorted(eq)
    twf, usf = _ffill(tw, dates), _ffill(us10, dates)
    rows = []
    for d in dates:
        if d not in twf:
            continue
        ey, pe, cov, n = eq[d]
        rows.append([d, ey, pe, twf[d], round(ey - twf[d], 3), usf.get(d), cov, n])
    if not rows:
        raise RuntimeError(f"ERP 無可用日期（盈餘殖利率 {len(eq)} 日、台 10Y {len(tw)} 日）")
    erps = [r[4] for r in rows]
    last = rows[-1]
    out = {
        "updated": now_tw(), "date": last[0],
        "latest": {"earnings_yield": last[1], "pe": last[2], "tw10y": last[3], "erp": last[4], "us10y": last[5],
                   "coverage_pct": last[6], "n": last[7], "tw10y_date": max(k for k in tw if k <= last[0])},
        "stats": {"days": len(rows), "from": rows[0][0], "pct": pct_rank(erps, last[4]), "min": min(erps),
                  "max": max(erps), "mean": round(sum(erps) / len(erps), 3)},
        "fields": ["date", "earnings_yield", "pe", "tw10y", "erp", "us10y", "coverage_pct", "n"],
        "rows": rows, "damodaran": damo,
        "notes": {"equity": n_eq, "tw10y": n_tw},
        "method": "隱含 ERP = 上市大盤盈餘殖利率（Σ盈餘/Σ市值，僅本益比>0 個股）− 台灣 10Y 公債殖利率",
        "source": "證交所 BWIBBU／MI_QFIIS（datalake 歷史＋當日官方 API）、櫃買中心公債殖利率曲線日檔、美國財政部、Damodaran ctryprem.xlsx",
    }
    return out


def run(st, blob) -> None:
    data = build(st, blob)
    put_json(blob, K_OUT, data)
    L = data["latest"]
    print(f"✓ macro_erp {data['date']}：盈餘殖利率 {L['earnings_yield']}%（PE {L['pe']}，覆蓋 {L['coverage_pct']}%）"
          f" − 台10Y {L['tw10y']}% = ERP {L['erp']}%；歷史 {data['stats']['days']} 日、分位 {data['stats']['pct']}；{data['notes']}")


if __name__ == "__main__":
    from app.datalake_store import DatalakeStore, open_blob_store
    os.environ["DATALAKE_MODE"] = "full"
    os.environ.setdefault("DATALAKE_DAYS", "450")
    run(DatalakeStore(), open_blob_store())
