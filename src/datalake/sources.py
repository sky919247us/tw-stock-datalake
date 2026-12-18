"""TWSE / TPEx 每日全市場資料來源。每個 fetcher 回傳 (DataFrame, 原始文字)；無資料（休市）回傳 (None, 原始文字)。"""
from __future__ import annotations

import datetime as dt
import json
import time

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 tw-stock-datalake"}
_last = [0.0]


def _get(url: str) -> str:
    wait = 3.0 - (time.time() - _last[0])  # 對同一來源至少間隔 3 秒，避免被限流
    if wait > 0:
        time.sleep(wait)
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=40)
            _last[0] = time.time()
            if r.status_code == 200:
                return r.text
        except requests.RequestException:
            pass
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"抓取失敗：{url}")


def _dedup(cols):
    seen, out = {}, []
    for c in cols:
        c = str(c).strip().replace("\n", "")
        seen[c] = seen.get(c, 0) + 1
        out.append(c if seen[c] == 1 else f"{c}_{seen[c]}")
    return out


def _frame(fields, data, date: dt.date) -> pd.DataFrame:
    df = pd.DataFrame(data, columns=_dedup(fields)).astype(str)
    for c in df.columns:
        df[c] = df[c].str.replace(r"<[^>]+>", "", regex=True).str.strip()
    df.insert(0, "date", pd.Timestamp(date))
    return df


def _twse_simple(path: str, date: dt.date, extra="selectType=ALLBUT0999"):
    raw = _get(f"https://www.twse.com.tw/{path}?response=json&date={date:%Y%m%d}&{extra}")
    d = json.loads(raw)
    if d.get("stat") != "OK" or not d.get("data"):
        return None, raw
    return _frame(d["fields"], d["data"], date), raw


def twse_price(date):
    raw = _get(f"https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&date={date:%Y%m%d}&type=ALLBUT0999")
    d = json.loads(raw)
    t = [t for t in d.get("tables", []) if t.get("fields") and t["fields"][0] == "證券代號"]
    if not t or not t[0].get("data"):
        return None, raw
    return _frame(t[0]["fields"], t[0]["data"], date), raw


def twse_insti(date):
    return _twse_simple("fund/T86", date)


def twse_valuation(date):
    return _twse_simple("exchangeReport/BWIBBU_d", date, "selectType=ALL")


def twse_foreign(date):
    return _twse_simple("fund/MI_QFIIS", date)


def _tpex(path: str, date: dt.date):
    roc = f"{date.year}%2F{date.month:02d}%2F{date.day:02d}"
    raw = _get(f"https://www.tpex.org.tw/www/zh-tw/{path}&date={roc}&response=json")
    d = json.loads(raw)
    t = next((t for t in d.get("tables") or [] if t.get("data") and t.get("fields")), None)  # 舊格式資料在 tables[1]
    if not t:
        return None, raw
    return _frame(t["fields"], t["data"], date), raw


# 上櫃三大法人舊格式（約 2018/1 中以前，16 欄）→ 新格式欄名，讓 query.py 的 insti view 通用
_TPEX_INSTI_OLD = {"外資及陸資買股數": "買進股數", "外資及陸資賣股數": "賣出股數", "外資及陸資淨買股數": "買賣超股數",
                   "投信買進股數": "買進股數_4", "投信賣股數": "賣出股數_4", "投信淨買股數": "買賣超股數_4",
                   "自營淨買股數": "買賣超股數_7", "三大法人買賣超股數": "三大法人買賣超股數合計"}


def tpex_price(date):
    return _tpex("afterTrading/dailyQuotes?", date)


def tpex_insti(date):
    df, raw = _tpex("insti/dailyTrade?type=Daily&sect=EW", date)
    if df is not None and "外資及陸資淨買股數" in df.columns:
        df = df.rename(columns=_TPEX_INSTI_OLD)
    return df, raw


def _twse_table(path: str, date: dt.date, extra: str, first_field: str):
    """新版 rwd 端點（tables 陣列），取第一欄為 first_field 的個股表。"""
    raw = _get(f"https://www.twse.com.tw/rwd/zh/{path}?date={date:%Y%m%d}&{extra}&response=json")
    d = json.loads(raw)
    t = [t for t in d.get("tables", []) if t.get("fields") and t["fields"][0] == first_field]
    if d.get("stat") != "OK" or not t or not t[0].get("data"):
        return None, raw
    return _frame(t[0]["fields"], t[0]["data"], date), raw


def twse_margin(date):
    # 個股融資融券彙總（單位：張）；重複欄名經 _dedup 後融券側為「買進_2、賣出_2、前日餘額_2、今日餘額_2」等
    return _twse_table("marginTrading/MI_MARGN", date, "selectType=ALL", "代號")


def twse_daytrade(date):
    # 個股當日沖銷交易（成交股數：股；金額：元）
    return _twse_table("dayTrading/TWTB4U", date, "selectType=All", "證券代號")


def _tpex_table(path: str, date: dt.date, first_field: str):
    roc = f"{date.year}%2F{date.month:02d}%2F{date.day:02d}"
    raw = _get(f"https://www.tpex.org.tw/www/zh-tw/{path}date={roc}&response=json")
    d = json.loads(raw)
    t = [t for t in d.get("tables") or [] if t.get("fields") and t["fields"][0] == first_field]
    if not t or not t[0].get("data"):
        return None, raw
    return _frame(t[0]["fields"], t[0]["data"], date), raw


def tpex_margin(date):
    # 上櫃個股融資融券餘額（單位：張）
    return _tpex_table("margin/balance?", date, "代號")


def tpex_daytrade(date):
    # 上櫃個股當日沖銷交易（成交股數：股；金額：元）
    return _tpex_table("intraday/stat?type=Daily&", date, "證券代號")


def tpex_valuation(date):
    # 上櫃個股本益比、殖利率、股價淨值比（afterTrading/peQryDate）
    return _tpex("afterTrading/peQryDate?", date)


def tpex_foreign(date):
    # 上櫃僑外資及陸資持股比例（insti/qfii），含發行股數
    return _tpex("insti/qfii?", date)


DATASETS = {
    "twse_price": twse_price,          # 上市每日收盤（MI_INDEX）
    "twse_insti": twse_insti,          # 上市三大法人（T86）
    "twse_valuation": twse_valuation,  # 上市本益比、殖利率、淨值比（BWIBBU_d）
    "twse_foreign": twse_foreign,      # 上市外資持股、發行股數（MI_QFIIS）
    "tpex_price": tpex_price,          # 上櫃每日收盤
    "tpex_insti": tpex_insti,          # 上櫃三大法人
    "twse_margin": twse_margin,        # 上市個股融資融券（MI_MARGN，張）
    "tpex_margin": tpex_margin,        # 上櫃個股融資融券（margin/balance，張）
    "twse_daytrade": twse_daytrade,    # 上市個股當沖（TWTB4U，股）
    "tpex_daytrade": tpex_daytrade,    # 上櫃個股當沖（intraday/stat，股）
    "tpex_valuation": tpex_valuation,  # 上櫃本益比、殖利率、淨值比（peQryDate）
    "tpex_foreign": tpex_foreign,      # 上櫃外資持股、發行股數（insti/qfii）
}
