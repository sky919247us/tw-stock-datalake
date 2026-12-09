"""TWSE 公開資料抓取（含本地快取 data/raw/）。"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
UA = {"User-Agent": "Mozilla/5.0 tw50-predictor"}


def _session() -> requests.Session:
    """證交所偶發逾時／5xx：自動重試 3 次（間隔 5/10/20 秒），讀取逾時放寬到 60 秒。"""
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    s = requests.Session()
    retry = Retry(total=3, connect=3, read=3, backoff_factor=5,
                  status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


HTTP = _session()


def _num(s) -> float:
    s = str(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return float("nan")


def fetch_daily_close(date: dt.date) -> pd.DataFrame:
    """MI_INDEX ALLBUT0999：當日全部上市證券收盤價。欄位 code,name,close,volume。"""
    path = RAW / f"MI_INDEX_{date:%Y%m%d}.json"
    if not path.exists():
        url = f"https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&date={date:%Y%m%d}&type=ALLBUT0999"
        r = HTTP.get(url, headers=UA, timeout=(10, 60))
        r.raise_for_status()
        RAW.mkdir(parents=True, exist_ok=True)
        path.write_text(r.text, encoding="utf-8")
    d = json.loads(path.read_text(encoding="utf-8"))
    tables = [t for t in d.get("tables", []) if t.get("fields") and t["fields"][0] == "證券代號"]
    if not tables:
        raise ValueError(f"{date} 無收盤資料（休市？）")
    t = tables[0]
    f = t["fields"]
    rows = [
        {
            "code": r[f.index("證券代號")].strip(),
            "name": r[f.index("證券名稱")].strip(),
            "close": _num(r[f.index("收盤價")]),
            "volume": _num(r[f.index("成交股數")]),
        }
        for r in t["data"]
    ]
    return pd.DataFrame(rows)


def fetch_company_basic(snapshot: str | None = None) -> pd.DataFrame:
    """t187ap03_L：上市公司基本資料（僅提供最新快照，用於歷史日期時為近似值）。
    欄位 code,shares,industry。"""
    files = sorted(RAW.glob("t187ap03_L_*.json"))
    if snapshot:
        files = [RAW / f"t187ap03_L_{snapshot}.json"]
    if not files or not files[-1].exists():
        r = HTTP.get("https://openapi.twse.com.tw/v1/opendata/t187ap03_L", headers=UA, timeout=(10, 60))
        r.raise_for_status()
        p = RAW / f"t187ap03_L_{dt.date.today():%Y%m%d}.json"
        p.write_text(r.text, encoding="utf-8")
        files = [p]
    data = json.loads(files[-1].read_text(encoding="utf-8"))
    return pd.DataFrame(
        {
            "code": [x["公司代號"].strip() for x in data],
            "shares": [_num(x["已發行普通股數或TDR原股發行股數"]) for x in data],
            "industry": [x["產業別"].strip() for x in data],
        }
    )
