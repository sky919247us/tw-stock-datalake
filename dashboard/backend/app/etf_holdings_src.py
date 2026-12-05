"""ETF 每日完整持股（MoneyDJ 基金持股頁，含主動式 ETF 與一般 ETF）與昨今比對。

來源：https://www.moneydj.com/ETF/X/Basic/Basic0007B.xdjhtm?etfId={code}.TW
（各投信每日持股揭露的彙整；欄位為 個股名稱、持股比例(%)、持有股數）。
TWSE/TPEx/MOPS 無統一的 ETF 每日完整持股 API，故用此頁；海外持股、期貨、現金等無台股代號的列略過。
本模組不依賴 store，供後端（stock_impl）與盤後 precompute_active_etf.py 共用。
"""
from __future__ import annotations

import re

ACTIVE_ETFS = ["00981A", "00406A", "00403A", "00991A", "00982A", "00980A"]  # 前端 22 號檔的分頁
GENERAL_ETFS = ["0050", "006208", "0056", "00878", "00919", "00929", "00713", "009816"]
URL = "https://www.moneydj.com/ETF/X/Basic/Basic0007B.xdjhtm?etfId={code}.TW"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

_ROW = re.compile(r">([^<>]+?)\((\w{4,6})\.(TWO|TW)\)</a></td>\s*<td[^>]*>([-\d.,]*)</td>\s*<td[^>]*>([-\d.,]*)</td>")
_DATE = re.compile(r"(20\d\d)/(\d\d)/(\d\d)")
_TITLE = re.compile(r"([^\s>]+)\((\w+)\.TW\)-")


def _f(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def parse(html: str, code: str) -> dict | None:
    """回 {code, name, date, rows:[{code,name,market,weight,shares,lots}]}；解析不到持股回 None。"""
    rows = []
    for name, c, sfx, w, sh in _ROW.findall(html):
        shares = _f(sh)
        rows.append({"code": c, "name": name.strip(), "market": "TPEX" if sfx == "TWO" else "TWSE",
                     "weight": _f(w), "shares": int(shares) if shares is not None else None,
                     "lots": round(shares / 1000) if shares is not None else None})
    if not rows:
        return None
    m = _DATE.search(html[html.find("stable3") - 3000 if "stable3" in html else 0:]) or _DATE.search(html)
    t = _TITLE.search(html)
    return {"code": code, "name": t.group(1) if t and t.group(2) == code else "",
            "date": f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else "", "rows": rows}


def fetch_sync(code: str, timeout: float = 30) -> dict | None:
    import httpx
    r = httpx.get(URL.format(code=code), headers={"User-Agent": UA}, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    return parse(r.text, code)


async def fetch_async(code: str, client) -> dict | None:
    r = await client.get(URL.format(code=code), headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    return parse(r.text, code)


def diff(today: dict, prev: dict | None) -> dict:
    """昨今比對。回 {date, prev_date, has_diff, added, reduced, holdings}（張數以 1000 股換算）。"""
    holdings = [{"code": r["code"], "name": r["name"], "market": r["market"], "weight": r["weight"],
                 "lots": r["lots"]} for r in today["rows"]]
    holdings.sort(key=lambda r: -(r["weight"] or 0))
    out = {"date": today.get("date", ""), "prev_date": "", "has_diff": False, "added": [], "reduced": [],
           "holdings": holdings}
    if not prev or not prev.get("rows") or prev.get("date") == today.get("date"):
        return out
    old = {r["code"]: r for r in prev["rows"]}
    new = {r["code"]: r for r in today["rows"]}
    added, reduced = [], []
    for c in set(old) | set(new):
        a, b = old.get(c), new.get(c)
        sh_a = (a or {}).get("shares") or 0
        sh_b = (b or {}).get("shares") or 0
        d_sh = sh_b - sh_a
        if d_sh == 0:
            continue
        w_a, w_b = (a or {}).get("weight") or 0, (b or {}).get("weight") or 0
        ref = b or a
        row = {"code": c, "name": ref["name"], "market": ref["market"], "lots": round(sh_b / 1000),
               "diff_lots": round(d_sh / 1000) if abs(d_sh) >= 500 else (1 if d_sh > 0 else -1),
               "weight": round(w_b, 2), "diff_weight": round(w_b - w_a, 2),
               "tag": "新建倉" if a is None else ("出清" if b is None else "")}
        (added if d_sh > 0 else reduced).append(row)
    added.sort(key=lambda r: -r["diff_lots"])
    reduced.sort(key=lambda r: r["diff_lots"])
    out.update({"prev_date": prev.get("date", ""), "has_diff": True, "added": added, "reduced": reduced})
    return out
