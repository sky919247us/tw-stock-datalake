"""/api/alerts、/api/conferences、/api/ptt-hot、/api/ptt-article 實作。

上游失敗一律回空資料＋sources 說明（不丟 500）。快取走 stock_impl.cached()。
"""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter

from starlette.concurrency import run_in_threadpool

from .stock_impl import TZ, BROWSER_UA, _get, _num, _int, _roc_to_iso, cached, sql
from .sources.http import client
from .analytics import _out_market, _limits

TWSE_NOTICE_RWD = "https://www.twse.com.tw/rwd/zh/announcement/notice"
TWSE_NOTICE_OA = "https://openapi.twse.com.tw/v1/announcement/notice"
TWSE_PUNISH_OA = "https://openapi.twse.com.tw/v1/announcement/punish"
TPEX_OA = "https://www.tpex.org.tw/openapi/v1/"
MOPS_CONF = "https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1"
PTT = "https://www.ptt.cc"


def _today() -> dt.date:
    return dt.datetime.now(TZ).date()


def _is_warrant(code: str) -> bool:
    return len(code or "") == 6 and code[:2] in ("03", "04", "05", "06", "07", "08", "70", "71", "72", "73")


def _dot_date(s: str) -> str:
    """'115.12.04' / '1151204' / '20261204' -> ISO"""
    d = re.findall(r"\d+", s or "")
    if len(d) == 1 and len(d[0]) == 8:
        return f"{d[0][:4]}-{d[0][4:6]}-{d[0][6:]}"
    return _roc_to_iso(s or "")


async def _json(url: str, **kw):
    r = await _get(url, timeout=30, **kw)
    return r.json()


# ================================================================ alerts
async def _twse_notice_range() -> list[dict]:
    """近 14 日上市注意股（含累計次數），取自 TWSE rwd（OpenAPI 只給當日、休市日為空）。"""
    end = _today()
    start = end - dt.timedelta(days=14)
    d = await _json(TWSE_NOTICE_RWD, params={"response": "json", "querytype": "1",
                                             "startDate": start.strftime("%Y%m%d"), "endDate": end.strftime("%Y%m%d")})
    f = d.get("fields") or []
    idx = {k: i for i, k in enumerate(f)}
    out = []
    for row in d.get("data") or []:
        g = lambda k: row[idx[k]] if k in idx and idx[k] < len(row) else ""
        code = str(g("證券代號")).strip()
        out.append({"code": code, "name": str(g("證券名稱")).strip(), "market": "TWSE",
                    "date": _dot_date(str(g("日期"))), "count": _int(g("累計次數")) or 0,
                    "reason": re.sub(r"<[^>]+>", "", str(g("注意交易資訊"))).strip(), "close": str(g("收盤價")).strip(),
                    "is_warrant": _is_warrant(code)})
    return out


async def _twse_punish() -> list[dict]:
    rows = await _json(TWSE_PUNISH_OA)
    out = []
    for r in rows or []:
        code = (r.get("Code") or "").strip()
        if not code:
            continue
        period = (r.get("DispositionPeriod") or "").strip()
        out.append({"code": code, "name": (r.get("Name") or "").strip(), "market": "TWSE",
                    "date": _dot_date(r.get("Date", "")), "period": period,
                    "reason": (r.get("ReasonsOfDisposition") or "").strip(),
                    "measure": (r.get("DispositionMeasures") or "").strip(),
                    "detail": (r.get("Detail") or "").strip(), "is_warrant": _is_warrant(code)})
    return out


async def _tpex(name: str) -> list[dict]:
    return await _json(TPEX_OA + name)


def _period_end(period: str) -> str:
    ds = re.findall(r"\d{2,4}[/.]?\d{2}[/.]?\d{2}", period or "")
    return _dot_date(ds[-1]) if ds else ""


async def alerts(force: bool = False) -> dict:
    srcs = {}

    async def safe(key, fn, label):
        v = await cached(f"ev:alerts:{key}", 1800, fn, force)
        srcs[key] = label if v is not None else f"{label}（抓取失敗）"
        return v or []

    tw_notice = await safe("twse_notice", _twse_notice_range, "TWSE 公布注意股票（近14日）")
    tw_disp = await safe("twse_punish", _twse_punish, "TWSE OpenAPI announcement/punish")
    tp_warn = await safe("tpex_warning", lambda: _tpex("tpex_trading_warning_information"),
                         "TPEx OpenAPI tpex_trading_warning_information")
    tp_disp_raw = await safe("tpex_disposal", lambda: _tpex("tpex_disposal_information"),
                             "TPEx OpenAPI tpex_disposal_information")
    tp_note = await safe("tpex_note", lambda: _tpex("tpex_trading_warning_note"),
                         "TPEx OpenAPI tpex_trading_warning_note（注意累計次數異常）")
    today = _today().isoformat()

    # ---- 上市
    tw_date = max((x["date"] for x in tw_notice), default="")
    tw_latest = [x for x in tw_notice if x["date"] == tw_date]
    tw_disp = [x for x in tw_disp if not _period_end(x["period"]) or _period_end(x["period"]) >= today]
    disp_codes = {x["code"] for x in tw_disp}
    tw_risk = sorted([x for x in tw_latest if x["count"] >= 2 and x["code"] not in disp_codes],
                     key=lambda x: -x["count"])
    # ---- 上櫃
    tp_notice = []
    for r in tp_warn:
        code = (r.get("SecuritiesCompanyCode") or "").strip()
        tp_notice.append({"code": code, "name": (r.get("CompanyName") or "").strip(), "market": "TPEX",
                          "date": _dot_date(r.get("Date", "")), "count": 0,
                          "reason": (r.get("TradingInformation") or "").strip(),
                          "close": (r.get("ClosePrice") or "").strip(), "is_warrant": _is_warrant(code)})
    tp_disp = []
    for r in tp_disp_raw:
        code = (r.get("SecuritiesCompanyCode") or "").strip()
        detail = (r.get("DisposalCondition") or "").strip().replace("* ", "\n* ").strip()
        mm = re.search(r"第[一二三四五六七八九十\d]+次處置", detail)
        period = (r.get("DispositionPeriod") or "").strip()
        tp_disp.append({"code": code, "name": (r.get("CompanyName") or "").strip(), "market": "TPEX",
                        "date": _dot_date(r.get("Date", "")), "period": period,
                        "reason": (r.get("DispositionReasons") or "").strip(),
                        "measure": mm.group(0) if mm else "處置中", "detail": detail, "is_warrant": _is_warrant(code)})
    tp_disp = [x for x in tp_disp if not _period_end(x["period"]) or _period_end(x["period"]) >= today]
    tp_dcodes = {x["code"] for x in tp_disp}
    tp_risk = []
    for r in tp_note:
        code = (r.get("SecuritiesCompanyCode") or "").strip()
        if not code or code in tp_dcodes:
            continue
        txt = (r.get("AccumulationSituation") or "").strip()
        cn = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6}
        mm = re.search(r"(\d+|[一二三四五六])次", txt)
        cnt = (int(mm.group(1)) if mm.group(1).isdigit() else cn[mm.group(1)]) if mm else 0
        tp_risk.append({"code": code, "name": (r.get("CompanyName") or "").strip(), "market": "TPEX",
                        "date": _dot_date(r.get("Date", "")), "count": cnt, "reason": txt,
                        "is_warrant": _is_warrant(code)})
    tp_date = max([x["date"] for x in tp_notice] + [x["date"] for x in tp_risk], default="")
    srcs["at_risk"] = ("上市：最新一日注意股中累計次數≥2 且未處置者（推估，非官方名單）；"
                       "上櫃：TPEx 注意累計次數異常資訊")
    return {"twse": {"date": tw_date, "at_risk": tw_risk, "notice": tw_latest, "disposal": tw_disp},
            "tpex": {"date": tp_date, "at_risk": tp_risk, "notice": tp_notice, "disposal": tp_disp},
            "sources": srcs}


# ================================================================ conferences
def _parse_mops_conf(html: str, market: str) -> list[dict]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    out = []
    for tr in soup.select("table#myTable tr[data-type=body]"):
        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td", recursive=False)]
        if len(tds) < 6:
            continue
        out.append({"code": tds[0], "name": tds[1], "market": market, "date": _roc_to_iso(tds[2]),
                    "time": tds[3], "location": tds[4], "summary": tds[5]})
    return out


async def _mops_conf_month(typek: str, y: int, m: int) -> list[dict]:
    r = await client().post(MOPS_CONF, headers={"User-Agent": BROWSER_UA}, timeout=40,
                            data={"encodeURIComponent": "1", "step": "1", "firstin": "1", "off": "1",
                                  "TYPEK": typek, "year": str(y - 1911), "month": f"{m:02d}", "co_id": ""})
    r.raise_for_status()
    return await run_in_threadpool(_parse_mops_conf, r.text, "TWSE" if typek == "sii" else "TPEX")


async def conferences(force: bool = False) -> dict:
    today = _today()
    frm, to = today - dt.timedelta(days=4), today + dt.timedelta(days=10)
    months = sorted({(frm.year, frm.month), (today.year, today.month), (to.year, to.month)})
    items, fail = [], []
    for typek in ("sii", "otc"):
        for y, m in months:
            v = await cached(f"ev:conf:{typek}:{y}{m:02d}", 3 * 3600,
                             lambda typek=typek, y=y, m=m: _mops_conf_month(typek, y, m), force)
            if v is None:
                fail.append(f"{typek} {y}/{m}")
            items += v or []
    seen, res = set(), []
    for x in sorted(items, key=lambda x: (x["date"], x["time"], x["code"])):
        k = (x["code"], x["date"], x["time"])
        if frm.isoformat() <= x["date"] <= to.isoformat() and k not in seen:
            seen.add(k)
            res.append(x)
    src = "MOPS 法人說明會一覽（t100sb02_1，上市＋上櫃）"
    return {"from_date": frm.isoformat(), "to_date": to.isoformat(), "count": len(res), "items": res,
            "sources": {"conferences": src + (f"；抓取失敗：{', '.join(fail)}" if fail else "")}}


# ================================================================ PTT
BULL = ("多", "漲", "噴", "紅", "買", "上車", "加碼", "起飛", "歐印", "all in", "抄底", "攻", "飆", "漲停")
BEAR = ("空", "跌", "崩", "綠", "賣", "下車", "停損", "逃", "出貨", "倒", "跌停", "死", "韭菜", "套")
KEYWORDS = {"台積電": "topic", "輝達": "topic", "聯準會": "topic", "降息": "bull", "升息": "bear", "川普": "topic",
            "關稅": "bear", "AI": "topic", "記憶體": "topic", "外資": "topic", "融資": "topic", "期貨": "topic",
            "老黃": "topic", "停損": "bear", "噴": "bull", "崩": "bear", "歐印": "bull", "逃命": "bear",
            "空軍": "bear", "多軍": "bull", "韭菜": "bear", "漲停": "bull", "跌停": "bear", "畢業": "bear",
            "上車": "bull", "下車": "bear", "加碼": "bull", "抄底": "bull", "出貨": "bear", "反彈": "bull"}


def _parse_index(html: str) -> tuple[list[dict], str]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    posts = []
    for e in soup.select("div.r-ent"):
        a = e.select_one("div.title a")
        if not a:
            continue
        href = a.get("href", "")
        nrec = e.select_one("div.nrec")
        posts.append({"title": a.get_text(strip=True), "path": href, "url": PTT + href,
                      "push": nrec.get_text(strip=True) if nrec else "",
                      "date": (e.select_one("div.date").get_text(strip=True) if e.select_one("div.date") else "")})
    prev = ""
    for b in soup.select("div.btn-group-paging a"):
        if "上頁" in b.get_text():
            prev = b.get("href") or ""
    return posts, prev


def _parse_article(html: str, path: str) -> dict:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    main = soup.select_one("#main-content")
    meta = {}
    for m in soup.select("div.article-metaline"):
        k, v = m.select_one(".article-meta-tag"), m.select_one(".article-meta-value")
        if k and v:
            meta[k.get_text(strip=True)] = v.get_text(strip=True)
    pushes = []
    for p in soup.select("div.push"):
        tag, uid, ct, tm = (p.select_one(c) for c in (".push-tag", ".push-userid", ".push-content", ".push-ipdatetime"))
        pushes.append({"tag": tag.get_text(strip=True) if tag else "", "user": uid.get_text(strip=True) if uid else "",
                       "content": (ct.get_text(strip=True) if ct else "").lstrip(": ").strip(),
                       "time": tm.get_text(strip=True) if tm else ""})
    body = ""
    if main:
        for el in main.select("div.article-metaline, div.article-metaline-right, div.push"):
            el.decompose()
        body = main.get_text().split("\n--\n")[0].strip()
    return {"path": path, "url": PTT + path, "title": meta.get("標題", ""), "author": meta.get("作者", ""),
            "time": meta.get("時間", ""), "body": body, "pushes": pushes,
            "push_count": sum(1 for p in pushes if p["tag"] == "推"),
            "boo_count": sum(1 for p in pushes if p["tag"] == "噓")}


async def _ptt_get(path: str, **kw) -> str:
    r = await _get(PTT + path, cookies={"over18": "1"}, timeout=30, **kw)
    return r.text


async def ptt_article(path: str, force: bool = False) -> dict:
    if not re.fullmatch(r"/bbs/[A-Za-z0-9_\-]+/M\.\d+\.A\.[0-9A-F]{3}\.html", path or ""):
        return {"path": path, "url": "", "title": "", "author": "", "time": "", "body": "", "pushes": [],
                "sources": {"ptt": "path 格式不符"}}

    async def fetch():
        return await run_in_threadpool(_parse_article, await _ptt_get(path), path)
    art = await cached(f"ev:pttart:{path}", 1800, fetch, force)
    if not art:
        return {"path": path, "url": PTT + path, "title": "", "author": "", "time": "", "body": "", "pushes": [],
                "sources": {"ptt": "抓取失敗"}}
    return {**art, "sources": {"ptt": "PTT Stock 板"}}


async def _stock_names() -> list[dict]:
    rows = await sql("""WITH d AS (SELECT DISTINCT date FROM price ORDER BY date DESC LIMIT 2)
        SELECT code, name, market, date, close FROM price WHERE date IN (SELECT date FROM d)
        ORDER BY code, date""")
    by: dict[str, dict] = {}
    for r in rows:
        x = by.setdefault(r["code"], {"code": r["code"], "name": r["name"], "market": r["market"], "prev": None, "close": None})
        x["prev"], x["close"] = x["close"], r["close"]
        x["name"] = r["name"]
    return list(by.values())


async def ptt_hot(force: bool = False) -> dict:
    async def fetch():
        # 1) 找最新閒聊文
        lst, _ = _parse_index(await _ptt_get("/bbs/Stock/search", params={"q": "閒聊"}))
        chat = next((p for p in lst if re.match(r"\[閒聊\]\s*\d{4}/\d{2}/\d{2}", p["title"])), None)
        # 2) 板面前 3 頁：爆文與標題
        posts, path = [], "/bbs/Stock/index.html"
        for _ in range(3):
            ps, prev = _parse_index(await _ptt_get(path))
            posts += ps
            if not prev:
                break
            path = prev
        art = await run_in_threadpool(_parse_article, await _ptt_get(chat["path"]), chat["path"]) if chat else None
        return {"chat": chat, "art": art, "posts": posts}

    raw = await cached("ev:ptthot", 600, fetch, force)
    base = {"title": "", "url": "https://www.ptt.cc/bbs/Stock/index.html", "fallback_note": "", "total_pushes": 0,
            "updated_at": "", "bull_total": 0, "bear_total": 0, "boom_posts": [], "keywords": [], "items": []}
    if not raw:
        return {**base, "sources": {"ptt": "PTT 抓取失敗"}}
    chat, art, posts = raw["chat"], raw["art"] or {"pushes": []}, raw["posts"]
    pushes = [p["content"] for p in art["pushes"] if p["content"]]
    today = _today()
    if chat:
        base["title"], base["url"] = chat["title"], chat["url"]
        m = re.search(r"(\d{4})/(\d{2})/(\d{2})", chat["title"])
        if m and m.group(0) != today.strftime("%Y/%m/%d"):
            base["fallback_note"] = f"今日尚無閒聊文，顯示 {m.group(0)} 的閒聊文"
    base["total_pushes"] = len(art["pushes"])
    if art["pushes"]:
        mm = re.search(r"\d{2}/\d{2}\s+\d{2}:\d{2}", art["pushes"][-1]["time"])
        base["updated_at"] = mm.group(0) if mm else art["pushes"][-1]["time"]
    base["bull_total"] = sum(1 for t in pushes if any(w in t for w in BULL))
    base["bear_total"] = sum(1 for t in pushes if any(w in t for w in BEAR))
    kc = Counter()
    for t in pushes:
        for w in KEYWORDS:
            if w.lower() in t.lower():
                kc[w] += 1
    base["keywords"] = [{"word": w, "count": n, "sentiment": KEYWORDS[w]} for w, n in kc.most_common(20)]
    seen = set()
    for p in posts:
        if p["push"] == "爆" and p["path"] not in seen:
            seen.add(p["path"])
            base["boom_posts"].append({"title": p["title"], "path": p["path"], "url": p["url"], "date": p["date"].strip()})
    # 個股提及：比對代號（4 碼）與名稱（≥2 字）於推文與板面標題
    names = await _stock_names()
    titles = [p["title"] for p in posts]
    items = []
    for s in names:
        code, name = str(s["code"]), str(s["name"] or "").strip()
        if len(code) != 4 or not code.isdigit():
            continue
        pat = re.compile(rf"(?<!\d){code}(?!\d)" + (f"|{re.escape(name)}" if len(name) >= 2 else ""))
        hp = [t for t in pushes if pat.search(t)]
        ht = [t for t in titles if pat.search(t)]
        if not hp and not ht:
            continue
        close, prev = s["close"], s["prev"]
        chg = round(close - prev, 2) if close is not None and prev else None
        items.append({"code": code, "name": name, "market": _out_market(s["market"]),
                      "close": close, "prev": prev, "change": chg,
                      "pct": round(chg / prev * 100, 2) if chg is not None else None,
                      **(dict(zip(("limit_up", "limit_down"), _limits(prev))) if prev else {}),
                      "count": len(hp) + len(ht), "samples": ht[:5], "pushes": hp[:5]})
    items.sort(key=lambda x: -x["count"])
    base["items"] = items[:30]
    base["sources"] = {"ptt": "PTT Stock 板（閒聊文推文＋板面前 3 頁）",
                       "mentions": "以 recent.parquet 代號／名稱比對推文與標題" if names else "無股票名單，提及排行為空"}
    return base


# ---------------------------------------------------------------- 目標價擷取（嚴格版）
# 舊規則（stock_impl.reports）：r"目標價[^\d]{0,8}(\d[\d,]*(?:\.\d+)?)(?![\d,.]*\s*(?:年|%|％|倍))" 與 r"(\d...)\s*元?\s*目標價"
# 誤抓：「目標價1次看」→1、「目標價4字頭」→4、「EPS上看22.8元 目標價曝光」→22.8（跨到前面的 EPS）、
#       「獲喊435元目標價卻遭外資血洗88億」→88、「目標價1.2萬」→1.2、他股的目標價（580 對 2330 股價 2000+）。
_TP_NUM = r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?"
_TP_BAD_UNIT = re.compile(r"\s*(?:%|％|倍|年|次|字頭|位數|檔|張|億|月|日|季|家|美元|美金|點|成|折|大關|檔)")
_TP_BAD_PRE = re.compile(r"(?:EPS|eps|每股|營收|獲利|盈餘|稅後|淨利|股價|收盤|成交|現價|報價|漲至|跌至|站上|跌破|漲到)[^\d]{0,4}$")
_TP_A = re.compile(r"目標價([^\d。！？!?|｜\n]{0,8}?)" + _TP_NUM + r"(萬)?")
_TP_B = re.compile(_TP_NUM + r"(萬)?\s*元\s*(?:的)?目標價")
_TP_CHG = re.compile(r"\s*元?\s*(?:降至|調降至|下修至|砍至|升至|調升至|上調至|上修至|調高至|調高到|降到|升到)\s*" + _TP_NUM)


def _tp_ok(text: str, start: int, end: int, val: float, wan: bool, price: float | None) -> bool:
    if wan:
        val *= 10000
    if _TP_BAD_UNIT.match(text[end:end + 4]):
        return False
    if _TP_BAD_PRE.search(text[max(0, start - 8):start]):
        return False
    if price and price > 0:
        return 0.3 * price <= val <= 5 * price
    return 5 <= val <= 100000


_TP_CLAUSE_SEP = re.compile(r"[，,。！!？?｜|、；;\s]+")
_TP_GENERIC = {"最高", "最低", "逾", "到", "至", "新高", "合理價", "每股", "上看", "看好", "買進", "目標價", "評等", "維持"}
_TP_OTHER_B = re.compile(r"(?:喊|給|看|估|列)([一-鿿]{2,5})$")
_TP_VERB = r"(?:上看|喊到|喊|看|調升至|調降至|調高至|下修至|上修至)"


def _tp_clause(text: str, pos: int) -> tuple[int, int]:
    """回傳 pos 所在子句的 [start, end)。"""
    st = 0
    for m in _TP_CLAUSE_SEP.finditer(text):
        if m.end() <= pos:
            st = m.end()
        elif m.start() >= pos:
            return st, m.start()
    return st, len(text)


def _tp_name_pos(text: str, name: str, code: str) -> list[int]:
    ps = []
    if code:
        ps += [m.start() for m in re.finditer(rf"(?<!\d){re.escape(code)}(?!\d)", text)]
    if name and len(name) >= 2:
        ps += [m.start() for m in re.finditer(re.escape(name), text)]
    return sorted(ps)


def extract_target_price(text: str, price: float | None = None, name: str = "", code: str = "",
                         other_names: "set[str] | frozenset[str]" = frozenset()) -> str:
    """嚴格擷取目標價（回傳字串，無則空字串）。
    要求「目標價」緊鄰數字（A: 目標價+≤8 非數字字元+數字；B: 數字+元+目標價），
    排除數字後接 %/倍/年/次/字頭/億/張 等單位、數字前接 EPS/營收/股價 等，
    並以現價（若提供）限制 0.3~5 倍；多個候選取第一個通過者；「A元降至B元」取新值。
    若提供 name/code 且文中出現本股：
      1) 文含「目標價」時，本股名後 8 字內「喊/看/上看/調升至…N元」優先；
      2) 候選所在子句無本股、但本股在別句，且該子句有「」『』或「喊+他名+數字元目標價」→ 視為他股略過；
      3) 候選所在子句無本股、但直接寫出其他上市櫃股名（other_names）→ 視為他股略過；
      4) 其餘依（子句含本股優先、距本股最近、位置）排序。"""
    text = text or ""
    npos = _tp_name_pos(text, name, code)
    keys = [k for k in (name if name and len(name) >= 2 else "", code) if k]
    if npos and "目標價" in text:
        vp = re.compile("(?:" + "|".join(re.escape(k) for k in keys) + r")([^\d，,。！!？?｜|、；;\s]{0,8}?)" + _TP_VERB
                        + r"\s*" + _TP_NUM + r"(萬)?\s*元")
        for m in vp.finditer(text):
            if re.search(r"EPS|eps|營收|獲利|股價|殖利率|毛利|本益比|漲幅", m.group(1)):
                continue
            ip, fp, wan = m.group(2), m.group(3) or "", m.group(4)
            try:
                v = float(ip.replace(",", "") + fp)
            except ValueError:
                continue
            if _tp_ok(text, m.start(2), m.end(3) if m.group(3) else m.end(2), v, bool(wan), price):
                return f"{v * (10000 if wan else 1):g}"
    cands = []
    for m in _TP_A.finditer(text):
        cands.append((m.start(), m.start(2), m.end(), m))
    for m in _TP_B.finditer(text):
        cands.append((m.start(), m.start(1), m.end() - len(m.group(0)) + len(m.group(0).split("元")[0]), m))
    scored = []
    for _, ns, ne, m in sorted(cands, key=lambda c: c[0]):
        if m.re is _TP_A:
            ip, fp, wan = m.group(2), m.group(3) or "", m.group(4)
            ne = m.end() - (1 if wan else 0)
        else:
            ip, fp, wan = m.group(1), m.group(2) or "", m.group(3)
            ne = m.start(3) if wan else m.start() + len(m.group(1)) + len(fp)
            ns = m.start(1)
        s = ip.replace(",", "") + fp
        try:
            v = float(s)
        except ValueError:
            continue
        if not _tp_ok(text, ns, ne + (1 if wan else 0), v, bool(wan), price):
            continue
        ch = _TP_CHG.match(text, m.end()) if m.re is _TP_A else None
        res = f"{v * (10000 if wan else 1):g}"
        if ch:
            v2 = float((ch.group(1).replace(",", "")) + (ch.group(2) or ""))
            if _tp_ok(text, ch.start(1), ch.end(), v2, False, price):
                res = f"{v2:g}"
        if not npos:
            return res
        cs, ce = _tp_clause(text, ns)
        in_clause = any(cs <= p < ce for p in npos)
        if not in_clause:
            pre = text[cs:ns]
            if re.search(r"[「『][^」』]*(?:大廠|龍頭|廠|概念股|業者|公司|代工|檔)[^」』]*[」』]", pre):
                continue
            pm = _TP_OTHER_B.search(pre[:pre.rfind("目標價")] if m.re is _TP_A and "目標價" in pre else pre)
            if pm and pm.group(1) not in _TP_GENERIC and not any(k in pm.group(1) for k in keys):
                continue
            seg = text[cs:ce]
            if other_names and any(o in seg for o in other_names
                                   if len(o) >= 2 and o not in keys and not any(o in k or k in o for k in keys)):
                continue
        dist = min(abs(p - ns) for p in npos)
        scored.append((0 if in_clause else 1, dist, ns, res))
    if not scored:
        return ""
    scored.sort()
    return scored[0][3]
