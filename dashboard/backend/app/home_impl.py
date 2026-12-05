"""首頁 /api/pulse：大盤指數、類股漲跌、漲跌家數、近期除權息。欄位比照 api-samples/pulse.json。"""
from __future__ import annotations

import datetime as dt
from typing import Any

from .sources import twse
from .stock_impl import _get, _num, _roc_to_iso, cached, ex_dividend_calendar, meta, sql

# 綜合類（與子類重複）不列入
_SKIP = {"水泥窯製", "塑膠化工", "機電", "化學生技醫療", "電子工業"}


async def _sectors() -> list[dict] | None:
    async def fetch():
        r = await _get("https://openapi.twse.com.tw/v1/exchangeReport/MI_INDEX")
        out = []
        rows = r.json()
        for x in rows:
            if x["指數"] == "發行量加權股價指數":
                out.append({"_taiex": True, "close": _num(x["收盤指數"]), "date": _roc_to_iso(x["日期"]),
                            "change": (-1 if x["漲跌"] == "-" else 1) * (_num(x["漲跌點數"]) or 0),
                            "pct": _num(x["漲跌百分比"])})
        for x in rows:
            name = x["指數"]
            if not name.endswith("類指數") or name[:-3] in _SKIP:
                continue
            pct = _num(x["漲跌百分比"])
            out.append({"name": name[:-3], "close": _num(x["收盤指數"]), "pct": pct,
                        "date": _roc_to_iso(x["日期"])})
        return out or None
    return await cached("home:sectors", 1800, fetch)


async def _indices() -> dict:
    async def fetch():
        data = await twse.mis_quotes(["tse_t00.tw", "otc_o00.tw"])
        out = {}
        for m in data.get("msgArray", []):
            key = "taiex" if m.get("ch", "").startswith("t00") else "tpex_index"
            price = _num(m.get("z")) or None
            prev = _num(m.get("y")) or None
            d = m.get("d") or ""
            out[key] = {"available": bool(price and prev), "name": "加權指數" if key == "taiex" else "櫃買指數",
                        "date": f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d) == 8 else None, "close": price,
                        "change": round(price - prev, 2) if price and prev else None,
                        "pct": round((price - prev) / prev * 100, 2) if price and prev else None,
                        "live_time": (m.get("t") or "")[:5]}
        return out
    return await cached("home:indices", 30, fetch) or {}


async def _breadth() -> dict:
    rows = await sql("""WITH d AS (SELECT DISTINCT date FROM price ORDER BY date DESC LIMIT 2),
        t AS (SELECT p.code, p.date, p.close, lag(p.close) OVER (PARTITION BY p.code ORDER BY p.date) AS prev
              FROM price p WHERE p.date IN (SELECT date FROM d)
                AND p.market = 'TWSE' AND regexp_matches(p.code, '^[1-9][0-9]{3}$'))  -- 上市普通股，排除 ETF、權證
        SELECT strftime(CAST(max(date) AS DATE), '%Y-%m-%d') AS date,
               count(*) FILTER (WHERE close > prev) AS up,
               count(*) FILTER (WHERE close < prev) AS down,
               count(*) FILTER (WHERE close = prev) AS flat,
               count(*) FILTER (WHERE close >= prev * 1.095) AS up_limit,
               count(*) FILTER (WHERE close <= prev * 0.905) AS down_limit
        FROM t WHERE prev IS NOT NULL AND close > 0 AND date = (SELECT max(date) FROM d)""")
    r = rows[0] if rows else {}
    return {"available": bool(r.get("up") or r.get("down")), **r}


async def _exdiv(days: int = 14) -> list[dict]:
    cal = await ex_dividend_calendar() or []
    today = dt.date.today()
    end = (today + dt.timedelta(days=days)).isoformat()
    out = []
    for e in sorted(cal, key=lambda x: x["date"]):
        if not (today.isoformat() <= e["date"] <= end):
            continue
        m = await meta(e["code"]) or {}
        parts = []
        if e.get("cash"):
            parts.append(f"現金 {e['cash']:g} 元")
        if e.get("stock"):
            parts.append(f"配股 {e['stock']:g}")
        out.append({"date": e["date"], "code": e["code"], "name": m.get("name") or e["code"],
                    "market": m.get("market"), "market_label": m.get("market_label") or "",
                    "type": e.get("kind") or "息", "cash": e.get("cash") or 0.0, "detail": "、".join(parts)})
    return out


async def pulse(force: bool = False) -> dict[str, Any]:
    idx = await _indices()
    raw = await _sectors() or []
    close_taiex = next((x for x in raw if x.get("_taiex")), None)
    sectors = sorted((x for x in raw if not x.get("_taiex")), key=lambda s: -(s["pct"] or 0))
    # 非交易時段（週末、盤前）MIS 回的是無效快照：改用證交所收盤
    t0 = idx.get("taiex") or {}
    if close_taiex and (t0.get("date") or "") != dt.date.today().isoformat() or dt.date.today().weekday() >= 5:
        if close_taiex:
            idx["taiex"] = {"available": True, "name": "加權指數", "date": close_taiex["date"],
                            "close": close_taiex["close"], "change": close_taiex["change"], "pct": close_taiex["pct"]}
    try:
        breadth = await _breadth()
    except Exception as e:
        print(f"[home_impl] breadth: {e!r}")
        breadth = {"available": False}
    try:
        exdiv = await _exdiv()
    except Exception as e:
        print(f"[home_impl] exdiv: {e!r}")
        exdiv = []
    t = idx.get("taiex") or {}
    return {"taiex": t or {"available": False}, "tpex_index": idx.get("tpex_index") or {"available": False},
            "all_sectors": sectors, "top_sectors": sectors[:8], "weak_sectors": sectors[::-1][:8],
            "exdiv": exdiv, "breadth": breadth,
            "sources": {"sectors": "證交所收盤類股指數" if sectors else "證交所類股指數抓取失敗",
                        "taiex": "證交所盤中即時系統", "breadth": "證交所收盤（上市普通股，tw-stock-datalake）"},
            "live_date": t.get("date"), "live_time": t.get("live_time")}


# ---------------------------------------------------------------- 行事曆
ETF_RADAR_DATA = "https://sky919247us.github.io/tw-stock-datalake/data/"


async def _etf_review_events() -> list[dict]:
    async def fetch():
        p = (await _get(ETF_RADAR_DATA + "prediction.json")).json()
        t = (await _get(ETF_RADAR_DATA + "tip.json")).json()
        ev = []
        names = {"cutoff": "資料截止（定排名）", "announce": "成分股公告", "execution": "執行換股（尾盤調倉）", "effective": "新成分生效"}
        adds = "、".join(x["name"] for x in p.get("adds", [])) or "無"
        dels = "、".join(x["name"] for x in p.get("deletes", [])) or "無"
        for k, title in names.items():
            if p["dates"].get(k):
                ev.append({"date": p["dates"][k], "time": "", "cat": "idx", "title": f"0050 {p['quarter']} {title}",
                           "detail": f"{'公告' if p.get('final') else '預測'}納入：{adds}\n刪除：{dels}"})
        for x in p.get("timing", []):
            if x.get("action") in ("buy", "sell") and x.get("start"):
                ev.append({"date": x["start"], "time": "", "cat": "idx", "title": f"0050 納入股：{x['label']}",
                           "detail": f"{x['phase']}（至 {x.get('end') or '—'}）\n{x.get('note', '')}"})
        tnames = {"cutoff": "資料截止", "base": "審核基準日", "effective": "換股生效"}
        tadds = "、".join(x["name"] for x in t.get("adds", [])) or "無"
        tdels = "、".join(x["name"] for x in t.get("deletes", [])) or "無"
        for k, title in tnames.items():
            if t["dates"].get(k):
                ev.append({"date": t["dates"][k], "time": "", "cat": "idx", "title": f"009816 {t['review']} {title}",
                           "detail": f"預測納入：{tadds}\n刪除：{tdels}"})
        nxt = []
        if p["dates"].get("execution"):
            nxt.append({"date": p["dates"]["execution"], "title": "0050（富時台灣50）季度調整執行"})
        if t["dates"].get("effective"):
            nxt.append({"date": t["dates"]["effective"], "title": "009816（特選臺灣TOP 50）換股生效"})
        return {"events": ev, "next_index": nxt}
    return await cached("home:etf_review_cal", 3600, fetch) or {"events": [], "next_index": []}


async def calendar(days: int = 90) -> dict[str, Any]:
    today = dt.date.today()
    frm, to = today.isoformat(), (today + dt.timedelta(days=days)).isoformat()
    events: list[dict] = []
    # 除權息：同日彙整成一筆（只列近 14 天，避免太長）
    ex_to = (today + dt.timedelta(days=14)).isoformat()
    by_date: dict[str, list[str]] = {}
    for e in await ex_dividend_calendar() or []:
        if frm <= e["date"] <= ex_to:
            m = await meta(e["code"]) or {}
            parts = []
            if e.get("cash"):
                parts.append(f"配息 {e['cash']:.2f} 元")
            if e.get("stock"):
                parts.append(f"配股 {e['stock']:g}")
            by_date.setdefault(e["date"], []).append(f"{m.get('name') or e['code']} ({e['code']})｜{'、'.join(parts) or e.get('kind', '')}")
    for d, lines in by_date.items():
        events.append({"date": d, "time": "", "cat": "exdiv", "title": f"除權息 {len(lines)} 檔", "detail": "\n".join(lines)})
    etf = await _etf_review_events()
    events += [e for e in etf["events"] if frm <= e["date"] <= to]
    events.sort(key=lambda e: (e["date"], e["cat"] != "idx", e["time"]))
    return {"from": frm, "to": to, "events": events,
            "next_index": sorted((x for x in etf["next_index"] if x["date"] >= frm), key=lambda x: x["date"]),
            "sources": {"exdiv": "證交所 TWT48U、櫃買除權息預告", "idx": "tw-stock-datalake 季審預測",
                        "us": "美國經濟數據尚未收錄"}}
