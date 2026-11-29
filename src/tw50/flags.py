"""個股狀態旗標：處置股（證交所「公布處置有價證券」）。
0050 規則 3.4.1：處置股若被納入，生效日延到公告解除處置後。"""
from __future__ import annotations

import datetime as dt
import json
import re

import requests

UA = {"User-Agent": "Mozilla/5.0 tw-stock-datalake"}


def _roc_to_date(s: str) -> dt.date | None:
    m = re.match(r"(\d{2,3})/(\d{1,2})/(\d{1,2})", s.strip())
    if not m:
        return None
    return dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))


def disposition(today: dt.date, lookback_days: int = 40) -> dict[str, dict]:
    """回傳 {代號: {"start","end","measure","active"}}，只保留處置期間尚未結束或剛結束的普通股。"""
    start = today - dt.timedelta(days=lookback_days)
    r = requests.get("https://www.twse.com.tw/announcement/punish?response=json"
                     f"&startDate={start:%Y%m%d}&endDate={today:%Y%m%d}", headers=UA, timeout=30)
    r.raise_for_status()
    d = json.loads(r.text)
    f = d.get("fields", [])
    out = {}
    for row in d.get("data", []):
        code = str(row[f.index("證券代號")]).strip()
        if not re.fullmatch(r"\d{4}", code):  # 排除權證等
            continue
        period = str(row[f.index("處置起迄時間")])
        parts = re.split(r"[～~]", period)
        s, e = (_roc_to_date(parts[0]), _roc_to_date(parts[-1])) if parts else (None, None)
        out[code] = {"name": str(row[f.index("證券名稱")]).strip(),
                     "start": s.isoformat() if s else "", "end": e.isoformat() if e else "",
                     "measure": str(row[f.index("處置措施")]).strip(),
                     "active": bool(e and e >= today)}
    return out
