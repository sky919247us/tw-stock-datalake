"""參考資料集（非每日快照）：除權息、減資、面額變更、ETF 分割、處置／注意股、月營收、季報、指數、產業別、下市櫃清單。

  python -m datalake.ref --datasets exdiv_twse,exdiv_tpex --start 2014-01-01 --end 2026-12-18 [--local DIR] [--resume] [--max-minutes N]
  python -m datalake.ref --list
  python -m datalake.ref --datasets exdiv_twse,exdiv_tpex,capred_twse,capred_tpex,parval_twse --start 2013-01-01 --end 2013-12-31
      （補 2013 年公司事件：價格從 2013 起；不帶 --resume，游標不會倒退）

物件路徑（period = 月 YYYY-MM／季 YYYYQn／年 YYYY／快照 YYYY-MM-DD）：
  ref_<name>/year=YYYY/<period>.parquet
  ref_<name>/_empty/<period>              （該期確定無資料）
  raw/ref_<name>/<period>.<json|html>.gz  （原始回應）
  _status/ref_cursor_<name>.txt           （下一個未定案期別的起日；--resume 從此繼續）
期別「定案」= 期末 + lag_days 已過；未定案期別每次都重抓覆寫、不推進游標、不寫 _empty。
每個 parquet 都有標準化欄位（見各 fetcher 說明）＋原始中文欄位（字串）。
月營收可用日：法定次月 10 日前公布（本資料不含個股實際公布日）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import io
import json
import re
import sys
import time

import pandas as pd
import requests

from .sources import UA, _dedup, _get, _last
from .store import open_store, to_parquet_bytes

TZ = dt.timezone(dt.timedelta(hours=8))


# ---------- 共用 ----------
def _post(url: str, data: dict) -> bytes:
    wait = 3.0 - (time.time() - _last[0])  # 與 _get 共用間隔
    if wait > 0:
        time.sleep(wait)
    for attempt in range(3):
        try:
            r = requests.post(url, data=data, headers=UA, timeout=60)
            _last[0] = time.time()
            if r.status_code == 200:
                return r.content
        except requests.RequestException:
            pass
        time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"抓取失敗：{url}")


def _get_bytes(url: str) -> bytes:
    wait = 3.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=40)
            _last[0] = time.time()
            if r.status_code == 200:
                return r.content
        except requests.RequestException:
            pass
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"抓取失敗：{url}")


def roc_date(s) -> pd.Timestamp | None:
    """民國／西元各種格式 → Timestamp：114年06月02日、114/06/02、114.06.18、115-10-16、1151118、2014/01/02、20140102。"""
    s = re.sub(r"<[^>]+>", "", str(s)).strip()
    m = re.match(r"^(\d{2,4})\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})", s)
    if m:
        y, mo, d = (int(x) for x in m.groups())
    else:
        m = re.match(r"^(\d{6,8})$", s)
        if not m:
            return None
        v = m.group(1)
        y, mo, d = int(v[:-4]), int(v[-4:-2]), int(v[-2:])
    if y < 1911:
        y += 1911
    try:
        return pd.Timestamp(y, mo, d)
    except ValueError:
        return None


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip(), errors="coerce")


def _clean(fields, data) -> pd.DataFrame:
    df = pd.DataFrame(data, columns=_dedup(fields)).astype(str)
    for c in df.columns:
        df[c] = df[c].str.replace(r"<[^>]+>", "", regex=True).str.replace("&nbsp;", " ").str.strip()
    return df


def _json_table(raw: str, first: str | None = None):
    d = json.loads(raw)
    if "tables" in d:
        tabs = [t for t in d.get("tables") or [] if t.get("fields") and t.get("data")]
        if first:
            tabs = [t for t in tabs if t["fields"][0] == first] or tabs
        return (tabs[0]["fields"], tabs[0]["data"]) if tabs else (None, None)
    if d.get("data") and d.get("fields"):
        return d["fields"], d["data"]
    return None, None


def _twse_range(path: str, a: dt.date, b: dt.date):
    raw = _get(f"https://www.twse.com.tw/rwd/zh/{path}?startDate={a:%Y%m%d}&endDate={b:%Y%m%d}&response=json")
    f, data = _json_table(raw)
    return (_clean(f, data) if f else None), raw


def _tpex_range(path: str, a: dt.date, b: dt.date):
    raw = _get(f"https://www.tpex.org.tw/www/zh-tw/{path}?startDate={a:%Y/%m/%d}&endDate={b:%Y/%m/%d}&response=json")
    f, data = _json_table(raw)
    return (_clean(f, data) if f else None), raw


def _std(df, market, date_col, code_col, name_col=None, **num_cols):
    """加上標準化欄位：market, date, code, name, 以及數值欄。"""
    df.insert(0, "market", market)
    df.insert(1, "date", [roc_date(x) for x in df[date_col]])
    df.insert(2, "code", df[code_col].str.strip())
    df.insert(3, "name", df[name_col].str.strip() if name_col else "")
    for k, c in num_cols.items():
        df[k] = _num(df[c]) if c in df else float("nan")
    return df


# ---------- C 除權息／減資／面額變更／ETF 分割（標準欄：close_before, ref_price） ----------
def exdiv_twse(a, b):
    df, raw = _twse_range("exRight/TWT49U", a, b)
    if df is not None:
        df = _std(df, "TWSE", "資料日期", "股票代號", "股票名稱", close_before="除權息前收盤價", ref_price="除權息參考價")
        df["event"] = "exdiv:" + df["權/息"]
    return df, raw


def exdiv_tpex(a, b):
    df, raw = _tpex_range("bulletin/exDailyQ", a, b)
    if df is not None:
        df = _std(df, "TPEx", "除權息日期", "代號", "名稱", close_before="除權息前收盤價", ref_price="除權息參考價")
        df["event"] = "exdiv:" + df["權/息"]
    return df, raw


def capred_twse(a, b):
    df, raw = _twse_range("reducation/TWTAUU", a, b)
    if df is not None:
        df = _std(df, "TWSE", "恢復買賣日期", "股票代號", "名稱", close_before="停止買賣前收盤價格", ref_price="恢復買賣參考價")
        df["event"] = "capred:" + df.get("減資原因", "")
    return df, raw


def capred_tpex(a, b):
    df, raw = _tpex_range("bulletin/revivt", a, b)
    if df is not None:
        df = _std(df, "TPEx", "恢復買賣日期", "股票代號", "名稱", close_before="最後交易日之收盤價格", ref_price="減資恢復買賣開始日參考價格")
        df["event"] = "capred:" + df.get("減資原因", "")
    return df, raw


def parval_twse(a, b):
    df, raw = _twse_range("change/TWTB8U", a, b)
    if df is not None:
        df = _std(df, "TWSE", "恢復買賣日期", "股票代號", "名稱", close_before="停止買賣前收盤價格", ref_price="恢復買賣參考價")
        df["event"] = "parvalue"
    return df, raw


def parval_tpex(a, b):
    """上櫃變更股票面額恢復買賣參考價（TPEx bulletin/pvChgRslt，2019-09 起才有案例）。"""
    df, raw = _tpex_range("bulletin/pvChgRslt", a, b)
    if df is not None:
        df = _std(df, "TPEx", "恢復買賣日期", "證券代號", "證券名稱", close_before="最後交易日之收盤價格", ref_price="恢復買賣開始參考價")
        df["event"] = "parvalue"
    return df, raw


def etfsplit_twse(a, b):
    df, raw = _twse_range("split/TWTCAU", a, b)
    if df is not None:
        df = _std(df, "TWSE", "恢復買賣日期", "ETF代號", "名稱", close_before="停止買賣前收盤價格", ref_price="恢復買賣參考價")
        df["event"] = "etfsplit:" + df["分割(反分割)"]
    return df, raw


# ---------- D 處置／注意（標準欄：date=公告日, start, end, condition） ----------
def _range_cols(df, col):
    parts = df[col].str.split(r"[～~\-至]+", n=1, regex=True)
    df["start"] = [roc_date(p[0]) if len(p) > 0 else None for p in parts]
    df["end"] = [roc_date(p[1]) if len(p) > 1 else None for p in parts]
    return df


def disposal_twse(a, b):
    df, raw = _twse_range("announcement/punish", a, b)
    if df is not None:
        df = _range_cols(_std(df, "TWSE", "公布日期", "證券代號", "證券名稱"), "處置起迄時間")
        df["condition"] = df.get("處置條件", "") + " " + df.get("處置內容", "")
    return df, raw


def disposal_tpex(a, b):
    df, raw = _tpex_range("bulletin/disposal", a, b)
    if df is not None:
        df = _range_cols(_std(df, "TPEx", "公布日期", "證券代號", "證券名稱"), "處置起訖時間")
        df["condition"] = df.get("處置原因", "") + " " + df.get("處置內容", "")
    return df, raw


def notice_twse(a, b):
    df, raw = _twse_range("announcement/notice", a, b)
    if df is not None:
        df = _std(df, "TWSE", "日期", "證券代號", "證券名稱")
        df["condition"] = df.get("注意交易資訊", "")
    return df, raw


def notice_tpex(a, b):
    df, raw = _tpex_range("bulletin/attention", a, b)
    if df is not None:
        df = _std(df, "TPEx", "公告日期", "證券代號", "證券名稱")
        df["condition"] = df.get("注意交易資訊", "")
    return df, raw


# ---------- I 指數（標準欄：date, index_name, open, high, low, close） ----------
def _index_frame(df, name, date_col, o, h, l, c):
    out = pd.DataFrame({"date": [roc_date(x) for x in df[date_col]], "index_name": name})
    for k, col in (("open", o), ("high", h), ("low", l), ("close", c)):
        out[k] = _num(df[col]) if col else float("nan")
    return out


def index_taiex(a, b):
    raw = _get(f"https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date={a:%Y%m}01&response=json")
    f, data = _json_table(raw)
    if not f:
        return None, raw
    return _index_frame(_clean(f, data), "TAIEX", f[0], f[1], f[2], f[3], f[4]), raw


def index_taiex_tr(a, b):
    raw = _get(f"https://www.twse.com.tw/rwd/zh/TAIEX/MFI94U?date={a:%Y%m}01&response=json")
    f, data = _json_table(raw)
    if not f:
        return None, raw
    return _index_frame(_clean(f, data), "TAIEX_TR", f[0], None, None, None, f[1]), raw


def index_tpex(a, b):
    raw = _get(f"https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?date={a:%Y/%m}/01&response=json")
    f, data = _json_table(raw)
    if not f:
        return None, raw
    return _index_frame(_clean(f, data), "TPEX", "日期", "開市", "最高", "最低", "收市"), raw


# ---------- E 月營收（MOPS 彙總表，big5 HTML；標準欄：market, ym, code, name, rev, rev_lm, rev_ly, rev_cum, rev_cum_ly, industry） ----------
def revenue(a, b):
    rows, raws = [], {}
    for mk, market in (("sii", "TWSE"), ("otc", "TPEx")):
        content = _get_bytes(f"https://mopsov.twse.com.tw/nas/t21/{mk}/t21sc03_{a.year - 1911}_{a.month}_0.html")
        raws[mk] = content.decode("big5", errors="ignore")
        if len(content) < 50000:
            continue
        txt = raws[mk]
        inds = re.findall(r"產業別：\s*([^<\s]+)", txt)
        tabs = [t for t in pd.read_html(io.StringIO(txt)) if t.shape[1] >= 10]
        for i, t in enumerate(tabs):
            t.columns = [c[1] if isinstance(c, tuple) else c for c in t.columns]
            t = t[t.iloc[:, 0].astype(str).str.fullmatch(r"[0-9A-Z]\d{3}[0-9A-Z]*")]
            for r in t.itertuples(index=False):
                rows.append((market, f"{a:%Y-%m}", str(r[0]), str(r[1]), *[pd.to_numeric(str(r[k]).replace(",", ""), errors="coerce") for k in (2, 3, 4, 7, 8)],
                             inds[i] if i < len(inds) else ""))
    raw = json.dumps(raws, ensure_ascii=False)
    if not rows:
        return None, raw
    df = pd.DataFrame(rows, columns=["market", "ym", "code", "name", "rev", "rev_lm", "rev_ly", "rev_cum", "rev_cum_ly", "industry"])
    df = df.drop_duplicates(["market", "code"])
    df.insert(1, "date", pd.Timestamp(a.year, a.month, 1))
    nm = pd.Timestamp(a.year, a.month, 1) + pd.offsets.MonthBegin(1)
    df["avail_date"] = nm + pd.Timedelta(days=9)  # 法定公布期限：次月 10 日
    return df, raw


# ---------- F 季報彙總（MOPS t163sb04 綜合損益、t163sb05 資產負債；損益為年初累計） ----------
_FIN_PAT = {
    "revenue": [r"^營業收入(合計)?$", r"^淨收益$", r"^收益(合計)?$", r"^收入(合計)?$"],
    "op_income": [r"^營業利益(（損失）)?$"],
    "ni_parent": [r"^淨利（(淨)?損）歸屬於母公司業主$"],
    "ni_total": [r"^本期(稅後)?淨利（(淨)?損）$"],
    "eps": [r"^基本每股盈餘（元）$"],
    "equity_total": [r"^權益(總計|總額)$"],
    "total_assets": [r"^資產(總計|總額)$"],
    "equity_parent": [r"^歸屬於母公司業主(之)?權益(合計)?$"],
}


def _fin_tables(html: str, items):
    out = []
    try:
        tabs = pd.read_html(io.StringIO(html))
    except ValueError:
        return out
    for i, t in enumerate(tabs):
        cols = [str(c).replace(" ", "") for c in t.columns]
        t.columns = cols
        if "公司代號" not in cols:
            continue
        d = pd.DataFrame({"code": t["公司代號"].astype(str).str.strip(),
                          "name": t["公司名稱"].astype(str).str.strip() if "公司名稱" in cols else "", "table_no": i})
        for item in items:
            hit = next((c for p in _FIN_PAT[item] for c in cols if re.match(p, c)), None)
            d[item] = _num(t[hit]) if hit else float("nan")
        out.append(d[d.code.str.fullmatch(r"[0-9A-Z]{4,6}")])
    return out


def financials(a, b):
    q = (a.month - 1) // 3 + 1
    raws, frames = {}, []
    for mk, market in (("sii", "TWSE"), ("otc", "TPEx")):
        parts = {}
        for ep, items in (("t163sb04", ["revenue", "op_income", "ni_parent", "ni_total", "eps"]),
                          ("t163sb05", ["total_assets", "equity_parent", "equity_total"])):
            content = _post(f"https://mopsov.twse.com.tw/mops/web/ajax_{ep}",
                            dict(encodeURIComponent=1, step=1, firstin=1, off=1, isQuery="Y",
                                 TYPEK=mk, year=str(a.year - 1911), season=f"{q:02d}"))
            html = content.decode("utf-8", "ignore")
            raws[f"{ep}_{mk}"] = html
            tabs = _fin_tables(html, items) if len(content) > 100000 else []
            parts[ep] = pd.concat(tabs).drop_duplicates("code") if tabs else None
        if parts["t163sb04"] is None:
            continue
        m = parts["t163sb04"]
        if parts["t163sb05"] is not None:
            m = m.merge(parts["t163sb05"].drop(columns=["name", "table_no"]), on="code", how="left")
        # 無子公司者「歸屬於母公司」欄為空，以本期淨利／權益總計代替
        m["ni_parent"] = m["ni_parent"].fillna(m["ni_total"])
        if "equity_parent" in m:
            m["equity_parent"] = m["equity_parent"].fillna(m["equity_total"])
        m.insert(0, "market", market)
        frames.append(m)
    raw = json.dumps(raws, ensure_ascii=False)
    if not frames:
        return None, raw
    df = pd.concat(frames, ignore_index=True)
    df.insert(1, "year", a.year)
    df.insert(2, "quarter", q)
    avail = {1: (0, 5, 15), 2: (0, 8, 14), 3: (0, 11, 14), 4: (1, 3, 31)}[q]  # 法定公告期限
    df["avail_date"] = pd.Timestamp(a.year + avail[0], avail[1], avail[2])
    return df, raw


# ---------- G 產業別（當前快照）、J 下市櫃清單（快照） ----------
def basics(a, b):
    raw_l = _get("https://openapi.twse.com.tw/v1/opendata/t187ap03_L")
    raw_o = _get("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O")
    L, O = pd.DataFrame(json.loads(raw_l)).astype(str), pd.DataFrame(json.loads(raw_o)).astype(str)
    l = pd.DataFrame({"market": "TWSE", "code": L["公司代號"], "name": L["公司簡稱"], "full_name": L["公司名稱"],
                      "industry_code": L["產業別"], "listing_date": [roc_date(x) if len(str(x)) == 8 else None for x in L["上市日期"]]})
    o = pd.DataFrame({"market": "TPEx", "code": O["SecuritiesCompanyCode"], "name": O["CompanyAbbreviation"],
                      "full_name": O["CompanyName"], "industry_code": O["SecuritiesIndustryCode"],
                      "listing_date": [roc_date(x) if len(str(x)) == 8 else None for x in O.get("DateOfListing", pd.Series([""] * len(O)))]})
    df = pd.concat([l, o], ignore_index=True)
    df.insert(0, "fetch_date", pd.Timestamp(a))
    return df, json.dumps({"twse": raw_l, "tpex": raw_o}, ensure_ascii=False)


# 上櫃終止原因類別（TPEx「終止上櫃公司」查詢的 reason 參數）
TPEX_DELIST_REASON = {0: "合併或股份轉換", 1: "轉換設立金控", 2: "轉上市", 3: "取消第二類股轉興櫃或公開發行",
                      4: "拒絕往來或退票", 5: "其他原因", 6: "管理股票終止上櫃"}


def _tpex_delisted(reason: int):
    """TPEx 終止上櫃公司，date=ALL 取全部年度（不帶 date 只回今年）；paging-size 放大避免只回前 10 筆。"""
    raw = _get("https://www.tpex.org.tw/www/zh-tw/company/deListed?date=ALL&reason="
               f"{reason}&paging-offset=0&paging-size=5000&response=json")
    t = (json.loads(raw).get("tables") or [{}])[0]
    data = t.get("data") or []
    if t.get("totalCount") is not None and len(data) < int(t["totalCount"]):
        raise RuntimeError(f"終止上櫃清單不完整：{len(data)}/{t['totalCount']}")
    return (_clean(t["fields"], data) if data else None), raw


def delist(a, b):
    """下市櫃清單快照。上市：TWSE 終止上市公司（2001 起）；上櫃：TPEx 終止上櫃公司全部年度（1992 起）。
    標準欄：market, code, name, delist_date, reason（原文）, reason_type（上櫃才有：TPEX_DELIST_REASON）。"""
    raw_l = _get("https://www.twse.com.tw/rwd/zh/company/suspendListingCsvAndHtml?type=open_data&response=json")
    L = pd.read_csv(io.StringIO(raw_l), dtype=str)
    l = pd.DataFrame({"market": "TWSE", "code": L.iloc[:, 2].str.strip(), "name": L.iloc[:, 1].str.strip(),
                      "delist_date": [roc_date(x) for x in L.iloc[:, 0]], "reason": "", "reason_type": ""})
    raws = {"twse": raw_l}
    O, raws["tpex"] = _tpex_delisted(-1)
    if O is None:
        raise RuntimeError("終止上櫃清單為空")
    typ = {}
    for k, label in TPEX_DELIST_REASON.items():
        t, raws[f"tpex_reason{k}"] = _tpex_delisted(k)
        if t is not None:
            typ.update({(c, d): label for c, d in zip(t["股票代號"].str.strip(), t["終止上櫃日期"])})
    code = O["股票代號"].str.strip()
    o = pd.DataFrame({"market": "TPEx", "code": code, "name": O["公司名稱"],
                      "delist_date": [roc_date(x) for x in O["終止上櫃日期"]], "reason": O["終止上櫃原因"],
                      "reason_type": [typ.get((c, d), "") for c, d in zip(code, O["終止上櫃日期"])]})
    df = pd.concat([l, o], ignore_index=True)
    df.insert(0, "fetch_date", pd.Timestamp(a))
    return df, json.dumps(raws, ensure_ascii=False)


# chunk：month / quarter / year / snapshot（以抓取日為期別，每天最多一次）；lag：期末後幾天才算定案
DATASETS = {
    "exdiv_twse": (exdiv_twse, "month", 3),
    "exdiv_tpex": (exdiv_tpex, "month", 3),
    "capred_twse": (capred_twse, "year", 3),
    "capred_tpex": (capred_tpex, "year", 3),
    "parval_twse": (parval_twse, "year", 3),
    "parval_tpex": (parval_tpex, "year", 3),
    "etfsplit_twse": (etfsplit_twse, "year", 3),
    "disposal_twse": (disposal_twse, "month", 3),
    "disposal_tpex": (disposal_tpex, "month", 3),
    "notice_twse": (notice_twse, "month", 3),
    "notice_tpex": (notice_tpex, "month", 3),
    "index_taiex": (index_taiex, "month", 3),
    "index_taiex_tr": (index_taiex_tr, "month", 3),
    "index_tpex": (index_tpex, "month", 3),
    "revenue": (revenue, "month", 45),
    "financials": (financials, "quarter", 100),
    "basics": (basics, "snapshot", 0),
    "delist": (delist, "snapshot", 0),
}


def periods(chunk: str, start: dt.date, end: dt.date):
    """回傳 [(label, 起日, 迄日)]。"""
    out = []
    if chunk == "snapshot":  # 快照只代表「今天」的清單
        t = dt.datetime.now(TZ).date()
        return [(t.isoformat(), t, t)]
    step = {"month": 1, "quarter": 3, "year": 12}[chunk]
    m0 = (start.month - 1) // step * step + 1 if chunk != "year" else 1
    a = dt.date(start.year, m0, 1)
    while a <= end:
        mi = a.month - 1 + step
        b = dt.date(a.year + mi // 12, mi % 12 + 1, 1) - dt.timedelta(days=1)
        label = {"month": f"{a:%Y-%m}", "quarter": f"{a.year}Q{(a.month - 1) // 3 + 1}", "year": f"{a.year}"}[chunk]
        out.append((label, a, b))
        a = b + dt.timedelta(days=1)
    return out


def _advance(store, ck: str, nxt: dt.date) -> None:
    """游標只前進不後退：補抓較早年度（如 --start 2013-01-01 --end 2013-12-31）不會把續傳游標拉回去。"""
    if store.exists(ck) and store.get(ck).decode().strip() >= nxt.isoformat():
        return
    store.put(ck, nxt.isoformat().encode())


def run(store, name, start, end, resume=False, force=False, deadline=None, today=None) -> str:
    fn, chunk, lag = DATASETS[name]
    today = today or dt.datetime.now(TZ).date()
    end = min(end, today)
    ck = f"_status/ref_cursor_{name}.txt"
    if resume and chunk != "snapshot" and store.exists(ck):
        start = max(start, dt.date.fromisoformat(store.get(ck).decode().strip()))
    stats = {"rows": 0, "fetched": 0, "skip": 0, "empty": 0, "error": 0}
    cursor_ok = True
    for label, a, b in periods(chunk, start, end):
        if deadline and time.time() > deadline:
            print(f"  {name} 到達時間上限，停在 {label}")
            return "timeout"
        final = chunk == "snapshot" or (b <= end and today > b + dt.timedelta(days=lag))  # 被 --end 截斷的期別不算定案
        k = f"ref_{name}/year={a.year}/{label}.parquet"
        if not force and final and (store.exists(k) or store.exists(f"ref_{name}/_empty/{label}")):
            stats["skip"] += 1
            if cursor_ok and chunk != "snapshot":
                _advance(store, ck, b + dt.timedelta(days=1))
            continue
        try:
            df, raw = fn(a, min(b, end) if chunk != "snapshot" else b)
        except Exception as e:
            print(f"  {name} {label} error: {e}", flush=True)
            stats["error"] += 1
            cursor_ok = False
            continue
        stats["fetched"] += 1
        ext = "html" if name in ("revenue", "financials") else "json"
        store.put(f"raw/ref_{name}/{label}.{ext}.gz", gzip.compress(raw.encode("utf-8")))
        if df is None or not len(df):
            if final:
                store.put(f"ref_{name}/_empty/{label}", b"")
            stats["empty"] += 1
        else:
            df = df.copy()
            df.columns = [str(c) for c in df.columns]
            if "code" in df.columns:  # 去掉「本日無資料」之類的填充列
                df = df[df["code"].astype(str).str.strip().ne("") & df["code"].notna()]
            df.insert(0, "period", label)
            store.put(k, to_parquet_bytes(df))
            stats["rows"] += len(df)
        if not final:
            cursor_ok = False
        if cursor_ok and chunk != "snapshot":
            _advance(store, ck, b + dt.timedelta(days=1))
        print(f"  {name} {label}: {0 if df is None else len(df)} 筆{'（未定案）' if not final else ''}", flush=True)
    print(f"{name} 完成：{stats}", flush=True)
    return "error" if stats["error"] else "ok"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default=",".join(DATASETS))
    ap.add_argument("--start", default="2014-01-01")
    ap.add_argument("--end", default=None, help="預設今天（台灣時間）")
    ap.add_argument("--local", help="寫入本機資料夾而非 R2")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-minutes", type=float, default=300)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        for k, (_, c, lag) in DATASETS.items():
            print(k, c, lag)
        return
    store = open_store(a.local)
    start = dt.date.fromisoformat(a.start)
    end = dt.date.fromisoformat(a.end) if a.end else dt.datetime.now(TZ).date()
    deadline = time.time() + a.max_minutes * 60
    res = {}
    for name in [x for x in a.datasets.split(",") if x]:
        res[name] = run(store, name, start, end, a.resume, a.force, deadline)
        if res[name] == "timeout":
            break
    print("結果：", res)
    if sum(v == "error" for v in res.values()) > len(res) / 2:
        sys.exit(1)


if __name__ == "__main__":
    main()
