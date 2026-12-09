"""首頁 /api/pulse：大盤指數、類股漲跌、漲跌家數、近期除權息。欄位比照 api-samples/pulse.json。"""
from __future__ import annotations

import datetime as dt
import re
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


# ---------------------------------------------------------------- 美國經濟數據（cat="us"）
_US_TTL = 12 * 3600
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"])}


def _et_to_tw(date_iso: str, hhmm: str) -> tuple[str, str]:
    """美東時間（含夏令）轉台灣時間，回 (date, 'HH:MM')。"""
    from zoneinfo import ZoneInfo
    y, mo, d = map(int, date_iso.split("-"))
    h, mi = map(int, hhmm.split(":"))
    t = dt.datetime(y, mo, d, h, mi, tzinfo=ZoneInfo("America/New_York")).astimezone(ZoneInfo("Asia/Taipei"))
    return t.date().isoformat(), t.strftime("%H:%M")


def _hm12(s: str) -> str:
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([AP]M)", s or "", re.I)
    if not m:
        return ""
    h = int(m.group(1)) % 12 + (12 if m.group(3).upper() == "PM" else 0)
    return f"{h:02d}:{m.group(2)}"


def _prev_month(date_iso: str) -> int:
    m = int(date_iso[5:7]) - 1
    return m or 12


def _us_ev(date_iso: str, hhmm: str, title: str, detail: str, src: str) -> dict:
    d, t = _et_to_tw(date_iso, hhmm)
    return {"date": d, "time": t, "cat": "us", "title": title, "detail": detail, "src": src}


async def _us_fomc() -> list[dict]:
    """聯準會 FOMC 行事曆頁：會期最後一天 14:00 ET 公布利率決議。"""
    async def fetch():
        html = (await _get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")).text
        out = []
        parts = re.split(r"(\d{4}) FOMC Meetings", html)
        for i in range(1, len(parts) - 1, 2):
            year = int(parts[i])
            for mon, days in re.findall(
                    r'fomc-meeting__month[^>]*><strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>\s*([\d\s\-*]+?)\s*</div>',
                    parts[i + 1], re.S):
                mon = mon.split("/")[-1]
                nums = re.findall(r"\d+", days)
                if mon not in _MONTHS or not nums:
                    continue
                # 跨月會期（如 Apr/May 30-1）：月份取最後一段，日取最後一個數字
                d = f"{year}-{_MONTHS[mon]:02d}-{int(nums[-1]):02d}"
                note = "（含經濟預測摘要）" if "*" in days else ""
                out.append(_us_ev(d, "14:00", "美國 FOMC 利率決議", f"聯準會 FOMC 會期 {days.strip()} {mon} {year}，決議於美東 14:00 公布；14:30 主席記者會{note}", "Fed"))
        return out
    return await cached("home:us_fomc", _US_TTL, fetch) or []


async def _us_bea() -> list[dict]:
    """BEA 發布時程：GDP（初估/修正/終值）、個人所得與支出（含 PCE 物價）。日期無年份，採當年。"""
    async def fetch():
        html = (await _get("https://www.bea.gov/news/schedule/full")).text
        year = dt.date.today().year
        out = []
        for date_s, tm, title in re.findall(r'release-date">([^<]+)</div>\s*<small[^>]*>([^<]*)</small>.*?release-title[^>]*>([^<]*)<', html, re.S):
            m = re.match(r"([A-Za-z]+)\s+(\d{1,2})", date_s.strip())
            title = " ".join(title.split())
            if not m or m.group(1) not in _MONTHS:
                continue
            d = f"{year}-{_MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
            hm = _hm12(tm) or "08:30"
            g = re.match(r"(?:GDP \((Advance|Second|Third) Estimate\)|Gross Domestic Product),?.*?(\d)(?:st|nd|rd|th) Quarter (\d{4})", title)
            if g:
                kind = {"Advance": "初估", "Second": "修正值", "Third": "終值"}.get(g.group(1), "")
                out.append(_us_ev(d, hm, f"美國 GDP{kind}（{g.group(3)} Q{g.group(2)}）", f"BEA：{title}", "BEA"))
                continue
            p = re.match(r"Personal Income and Outlays, ([A-Za-z]+) (\d{4})$", title)
            if p and p.group(1) in _MONTHS:
                out.append(_us_ev(d, hm, f"美國 PCE 物價（{_MONTHS[p.group(1)]}月）", f"BEA：{title}（含核心 PCE，聯準會偏好的通膨指標）", "BEA"))
        return out
    return await cached("home:us_bea", _US_TTL, fetch) or []


async def _us_census() -> list[dict]:
    """Census 經濟指標行事曆：零售銷售（Advance Monthly Sales）。"""
    async def fetch():
        html = (await _get("https://www.census.gov/economic-indicators/calendar-listview.html")).text
        out = []
        for title, date_s, tm, ref in re.findall(
                r'<td[^>]*><a [^>]*>([^<]*Advance Monthly Sales for Retail[^<]*)</a></td>\s*<td[^>]*>([^<]+)</td>\s*<td>([^<]*)</td>\s*<td>([^<]*)</td>', html):
            m = re.match(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", date_s.strip())
            r = re.match(r"([A-Za-z]+)\s+\d{4}", ref.strip())
            if not m or m.group(1) not in _MONTHS or not r or r.group(1) not in _MONTHS:
                continue
            d = f"{m.group(3)}-{_MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
            out.append(_us_ev(d, _hm12(tm) or "08:30", f"美國零售銷售（{_MONTHS[r.group(1)]}月）", f"Census：{title.strip()}，{ref.strip()}", "Census"))
        return out
    return await cached("home:us_census", _US_TTL, fetch) or []


async def _us_ff() -> list[dict]:
    """faireconomy 本週 JSON：補 CPI、非農（BLS 官網擋機器存取，只能取得本週）。參考月份＝發布月的前一月。"""
    async def fetch():
        rows = (await _get("https://nfs.faireconomy.media/ff_calendar_thisweek.json")).json()
        out = []
        for e in rows:
            if e.get("country") != "USD":
                continue
            name = e.get("title", "")
            if name == "CPI y/y":
                label = "CPI"
            elif name == "Non-Farm Employment Change":
                label = "非農就業"
            else:
                continue
            t = dt.datetime.fromisoformat(e["date"])  # 帶 -05:00/-04:00 offset
            d, hm = t.date().isoformat(), t.strftime("%H:%M")
            ev = _us_ev(d, hm, f"美國 {label}（{_prev_month(d)}月）",
                        f"{name}｜預期 {e.get('forecast') or '—'}｜前值 {e.get('previous') or '—'}（參考月份依發布月推算）", "faireconomy")
            out.append(ev)
        return out
    return await cached("home:us_ff", _US_TTL, fetch) or []


async def _us_fred() -> list[dict]:
    """FRED 網頁行事曆（免金鑰，robots 允許，Crawl-delay 1）：CPI（rid=10）、非農（rid=50）今天之後的發布日。
    FRED 通常只收錄下一次發布，無法涵蓋 90 天；時間為美國中部時間（CT）。"""
    import asyncio
    from zoneinfo import ZoneInfo

    async def fetch():
        today = dt.date.today()
        vs, ve = today.isoformat(), (today + dt.timedelta(days=130)).isoformat()
        out = []
        for i, (rid, label) in enumerate(((10, "CPI"), (50, "非農就業"))):
            if i:
                await asyncio.sleep(1.1)  # 遵守 Crawl-delay: 1
            html = (await _get(f"https://fred.stlouisfed.org/releases/calendar?rid={rid}&vs={vs}&ve={ve}&view=year&od=asc", headers={"User-Agent": "tw-dashboard/1.0 (python-httpx)"})).text
            for date_s, tm in re.findall(
                    r'font-weight: bold;">\s*[A-Za-z]+day ([A-Za-z]+ \d{1,2}, \d{4})\s*</span>.*?<td nowrap[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*>\s*<a href="/release\?rid=' + str(rid) + '"',
                    html, re.S):
                d0 = dt.datetime.strptime(date_s, "%B %d, %Y").date()
                if d0 <= today:
                    continue
                hm = _hm12(tm) or "07:30"
                h, mi = map(int, hm.split(":"))
                et = dt.datetime(d0.year, d0.month, d0.day, h, mi, tzinfo=ZoneInfo("America/Chicago")).astimezone(ZoneInfo("America/New_York"))
                d = et.date().isoformat()
                out.append(_us_ev(d, et.strftime("%H:%M"), f"美國 {label}（{_prev_month(d)}月）",
                                  f"FRED 發布行事曆：{'Consumer Price Index' if rid == 10 else 'Employment Situation'}，美東 {et.strftime('%H:%M')}（參考月份依發布月推算）", "FRED"))
        return out
    return await cached("home:us_fred", _US_TTL, fetch) or []


def _us_holidays(y: int) -> set[dt.date]:
    """美國聯邦假日（含週末順延的補假）。"""
    def nth(month, wd, n):  # 第 n 個星期 wd（0=一）；n=-1 為最後一個
        if n > 0:
            d = dt.date(y, month, 1)
            d += dt.timedelta(days=(wd - d.weekday()) % 7)
            return d + dt.timedelta(weeks=n - 1)
        d = dt.date(y, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(y, 12, 31)
        return d - dt.timedelta(days=(d.weekday() - wd) % 7)

    def obs(d):
        return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d
    fixed = [obs(dt.date(y, m, d)) for m, d in ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25))]
    return set(fixed + [nth(1, 0, 3), nth(2, 0, 3), nth(5, 0, -1), nth(9, 0, 1), nth(10, 0, 2), nth(11, 3, 4)])


async def _eia_schedule() -> dict[str, tuple[str, str]]:
    """EIA 官方假日順延表（schedule.php）：{原週三 ISO: (實際發布日 ISO, 美東 HH:MM)}。取不到回空 dict。"""
    async def fetch():
        html = (await _get("https://www.eia.gov/petroleum/supply/weekly/schedule.php",
                           headers={"User-Agent": "tw-dashboard/1.0 (python-httpx)"})).text
        out = {}
        for d_s, tm in re.findall(r'<th scope="row">[^<]+</th>\s*<td>([A-Za-z]+ \d{1,2}, \d{4})</td>\s*<td>[^<]*</td>\s*<td>([^<]*)</td>', html):
            d = dt.datetime.strptime(d_s, "%B %d, %Y").date()
            wed = d - dt.timedelta(days=(d.weekday() - 2) % 7)  # 該週的週三
            out[wed.isoformat()] = (d.isoformat(), _hm12(tm.replace(".", "")) or "12:00")
        return out
    try:
        return await cached("home:eia_sched", _US_TTL, fetch) or {}
    except Exception:
        return {}


async def _us_eia() -> list[dict]:
    """EIA 每週石油狀況報告（WPSR）：週三 10:30 美東；遇假日週以 EIA 官方順延表為準，
    官方表取不到時才依慣例推算（該週週一至週三遇聯邦假日 → 週四）。"""
    today = dt.date.today()
    sched = await _eia_schedule()
    out = []
    wed = today + dt.timedelta(days=(2 - today.weekday()) % 7)
    for i in range(4):
        w = wed + dt.timedelta(weeks=i)
        if w.isoformat() in sched:
            d_s, hhmm = sched[w.isoformat()]
            note = f"；本週遇美國假日，依 EIA 官方時程順延至 {d_s[5:].replace('-', '/')} {hhmm} 美東"
        elif sched:
            d_s, hhmm, note = w.isoformat(), "10:30", ""
        else:
            hol = _us_holidays(w.year) | _us_holidays(w.year - 1)
            delayed = any((w - dt.timedelta(days=k)) in hol for k in range(3))
            d_s, hhmm = ((w + dt.timedelta(days=1)).isoformat(), "12:00") if delayed else (w.isoformat(), "10:30")
            note = "；本週遇美國假日，依慣例推算順延至週四（實際以 EIA 公告為準）" if delayed else ""
        if d_s < today.isoformat():
            continue
        out.append(_us_ev(d_s, hhmm, "美國 EIA 原油庫存",
                          f"EIA 每週石油狀況報告（商業原油／汽油／餾分油庫存、煉油廠開工率）。週三 10:30 美東{note}", "EIA"))
    return out


def _us_nfp_est(months: int = 4) -> list[dict]:
    """非農就業依 BLS 慣例推算：參考週＝含 12 日的那週（週日至週六），發布日為該週週五 + 21 天；
    落在聯邦假日則再延一週。僅在 FRED／ff 尚未公布該月日期時補上，detail 註明為推算。"""
    today = dt.date.today()
    out = []
    for i in range(-1, months):
        y, m = (today.year * 12 + today.month - 1 + i) // 12, (today.year * 12 + today.month - 1 + i) % 12 + 1
        d12 = dt.date(y, m, 12)
        fri = d12 + dt.timedelta(days=(4 - d12.weekday()) % 7) if d12.weekday() != 5 else d12 - dt.timedelta(days=1)
        rel = fri + dt.timedelta(days=21)
        if rel in _us_holidays(rel.year) or (m == 12 and rel.day < 7):  # 12 月報告常延到 1 月第二個週五
            rel += dt.timedelta(days=7)
        if rel <= today:
            continue
        out.append(_us_ev(rel.isoformat(), "08:30", f"美國 非農就業（{m}月）",
                          "依 BLS 慣例推算（參考週後第三個週五，美東 08:30）；BLS 正式公布或 FRED 收錄後以官方日期為準", "推算"))
    return out


async def us_events() -> list[dict]:
    """各來源各自失敗不互相影響；FOMC/GDP/PCE/零售銷售取自官方時程，CPI/非農取 ff 本週＋FRED 下一次發布。
    ff 排在 FRED 前，同日同標題只留 ff（含預期／前值）。"""
    res = []
    for fn in (_us_fomc, _us_bea, _us_census, _us_ff, _us_fred, _us_eia):
        try:
            res += await fn()
        except Exception as e:
            print(f"[home_impl] {fn.__name__} 失敗: {e!r}")
    seen, out = set(), []
    for e in res:
        k = (e["date"], e["title"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    titles = {e["title"] for e in out}
    out += [e for e in _us_nfp_est() if e["title"] not in titles]  # 官方日期優先，推算只補缺
    return out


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
    events += [e for e in await us_events() if frm <= e["date"] <= to]
    events.sort(key=lambda e: (e["date"], e["cat"] != "idx", e["time"]))
    return {"from": frm, "to": to, "events": events,
            "next_index": sorted((x for x in etf["next_index"] if x["date"] >= frm), key=lambda x: x["date"]),
            "sources": {"exdiv": "證交所 TWT48U、櫃買除權息預告", "idx": "tw-stock-datalake 季審預測",
                        "us": "聯準會 FOMC 行事曆、BEA 發布時程（GDP/PCE）、Census 經濟指標（零售銷售）、faireconomy 本週行事曆（CPI/非農；BLS 官網擋機器存取，故僅本週）、EIA 原油庫存（依慣例推算）"}}
