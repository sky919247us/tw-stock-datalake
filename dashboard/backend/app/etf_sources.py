"""ETF 總覽各資料來源的抓取與解析（docs/ETF總覽規格.md §1）。

原則（規格 §0）：
- 不用 TWSE ETFortune（e添富，twse.com.tw/zh/ETFortune）任何端點：使用條款禁止爬蟲。
- 每個外部請求間隔 ≥ 0.7 秒（全域節流）、一般瀏覽器 UA、不帶偽造 referer/cookie；
  失敗由 urllib3 Retry 重試，最多 3 次（與 tw50.fetch.HTTP 同等設定，另允許 POST 與 52x）。
- parse_* 皆為純函式（輸入原始回應，輸出 dict/list），方便單元測試；fetch_* 才碰網路。
"""
from __future__ import annotations

import csv
import datetime as dt
import html as _html
import io
import re
import time
from collections import Counter
from urllib.parse import urlparse

from . import etf_holdings_src as hsrc

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
MIN_GAP = 0.75  # 秒；規格要求 ≥ 0.7

URL_TWSE_LIST = "https://openapi.twse.com.tw/v1/opendata/t187ap47_L"
URL_TPEX_FILTER = "https://info.tpex.org.tw/api/etfFilter"
URL_TPEX_PRODUCT = "https://info.tpex.org.tw/api/etfProduct?lang=zh-tw&query={code}"
URL_TPEX_EXDIV = "https://info.tpex.org.tw/api/etfExDivPopup"
URL_TPEX_PREPOST = "https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost"
URL_MIS_NAV = "https://mis.twse.com.tw/stock/data/all_etf.txt"
URL_TWSE_DIV = "https://www.twse.com.tw/rwd/zh/ETF/etfDiv?response=json"
URL_TWT48U = "https://www.twse.com.tw/rwd/zh/exRight/TWT48U?response=json"
URL_MDJ_BASIC = "https://www.moneydj.com/ETF/X/Basic/Basic0004.xdjhtm?etfId={code}.TW"  # 上櫃也用 .TW
URL_MDJ_DIV = "https://www.moneydj.com/ETF/X/Basic/Basic0005.xdjhtm?etfId={code}.TW"
URL_MDJ_HOLD = hsrc.URL
URL_TDCC = "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5"
URL_IND_TWSE = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
URL_IND_TPEX = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"

# 上市／上櫃產業別代碼 → 名稱（證交所產業分類；t187ap03_L 產業別、mopsfin_t187ap03_O SecuritiesIndustryCode）
INDUSTRY_NAMES = {
    "01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜",
    "08": "玻璃陶瓷", "09": "造紙工業", "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造業",
    "15": "航運業", "16": "觀光餐旅", "17": "金融保險業", "18": "貿易百貨業", "19": "綜合", "20": "其他業",
    "21": "化學工業", "22": "生技醫療業", "23": "油電燃氣業", "24": "半導體業", "25": "電腦及週邊設備業",
    "26": "光電業", "27": "通信網路業", "28": "電子零組件業", "29": "電子通路業", "30": "資訊服務業",
    "31": "其他電子業", "32": "文化創意業", "33": "農業科技業", "34": "電子商務", "35": "綠能環保",
    "36": "數位雲端", "37": "運動休閒", "38": "居家生活", "80": "管理股票", "91": "存託憑證",
}
OTHER_INDUSTRY = "其他／海外"


# ---------------------------------------------------------------- HTTP（節流＋重試＋計數）
class Fetcher:
    """requests.Session＋Retry（同 tw50.fetch.HTTP：3 次、5xx/429 重試），另加全域請求間隔與各主機請求數統計。"""

    def __init__(self, gap: float = MIN_GAP):
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        self.s = requests.Session()
        retry = Retry(total=3, connect=3, read=3, backoff_factor=2,
                      status_forcelist=(429, 500, 502, 503, 504, 520, 521, 522, 524),
                      allowed_methods=("GET", "POST"))
        self.s.mount("https://", HTTPAdapter(max_retries=retry))
        self.s.headers["User-Agent"] = UA
        self.gap = max(gap, 0.7)
        self._last = 0.0
        self.count: Counter = Counter()
        self.errors: Counter = Counter()

    def request(self, method: str, url: str, **kw):
        wait = self._last + self.gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        host = urlparse(url).netloc
        try:
            r = self.s.request(method, url, timeout=kw.pop("timeout", (10, 60)), **kw)
            r.raise_for_status()
            return r
        except Exception:
            self.errors[host] += 1
            raise
        finally:
            self._last = time.monotonic()
            self.count[host] += 1

    def get(self, url: str, **kw):
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw):
        return self.request("POST", url, **kw)

    @property
    def total(self) -> int:
        return sum(self.count.values())


# ---------------------------------------------------------------- 共用小工具
def num(s) -> float | None:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).replace(",", "").replace("%", "").strip()
    if s in ("", "-", "--", "N/A", "NA"):
        return None
    try:
        return float(s)
    except ValueError:
        m = re.match(r"^-?\d+(\.\d+)?", s)
        return float(m.group(0)) if m else None


def roc_to_iso(s) -> str | None:
    """'1151204' / '115/12/04' / '115年12月04日' → '2026-12-04'；西元 '2026/12/04'、'20261204'、'2026.12.04' 也接受。"""
    d = re.findall(r"\d+", str(s or ""))
    if len(d) == 1:
        x = d[0]
        if len(x) == 8:
            d = [x[:4], x[4:6], x[6:]]
        elif len(x) == 7:
            d = [x[:3], x[3:5], x[5:]]
    if len(d) < 3:
        return None
    y = int(d[0])
    y = y + 1911 if y < 1000 else y
    try:
        return dt.date(y, int(d[1]), int(d[2])).isoformat()
    except ValueError:
        return None


def clean_name(s: str | None) -> str:
    """HTML 實體還原、去掉「(原名：…)」「(原:…)」註記。"""
    s = _html.unescape(s or "").strip()
    return re.sub(r"\s*[（(]原[名]?[:：][^)）]*[)）]", "", s).strip()


def _none_if_na(s) -> str | None:
    s = (s or "").strip()
    return None if s in ("", "不適用", "無", "N/A", "-", "--") else s


def _strip_tags(s: str) -> str:
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", _html.unescape(s)).strip()


def decode_html(b: bytes) -> str:
    """依 meta charset 解碼（MoneyDJ 為 UTF-8；未宣告時先試 UTF-8 再退 Big5）。"""
    m = re.search(rb'charset=["\']?([A-Za-z0-9_-]+)', b[:4000])
    enc = m.group(1).decode("ascii").lower() if m else "utf-8"
    try:
        return b.decode(enc)
    except (LookupError, UnicodeDecodeError):
        try:
            return b.decode("utf-8")
        except UnicodeDecodeError:
            return b.decode("big5", "replace")


# ---------------------------------------------------------------- 上市清單（t187ap47_L）
def parse_twse_list(js: list) -> dict[str, dict]:
    out = {}
    for x in js or []:
        code = (x.get("基金代號") or "").strip()
        if not code.startswith("00"):
            continue
        out[code] = {
            "code": code, "name": clean_name(x.get("基金簡稱")), "full_name": clean_name(x.get("基金中文名稱")),
            "fund_type": (x.get("基金類型") or "").strip() or None,
            "index": _none_if_na(clean_name(x.get("標的指數/追蹤指數名稱"))),
            "foreign": (x.get("是否包含國外成分股") or "").strip() or None,
            "inception": roc_to_iso(x.get("成立日期")), "listing_date": roc_to_iso(x.get("上市日期")),
            "manager": (x.get("基金經理人") or "").strip() or None,
            "units": num(x.get("發行單位數/轉換數")), "custodian": (x.get("保管機構") or "").strip() or None,
        }
    return out


def fetch_twse_list(http: Fetcher) -> dict[str, dict]:
    return parse_twse_list(http.get(URL_TWSE_LIST).json())


# ---------------------------------------------------------------- 上櫃清單（etfFilter）與明細（etfProduct）
def parse_tpex_filter(js: dict) -> dict[str, dict]:
    out = {}
    for x in (js or {}).get("data", []) or []:
        code = (x.get("stockNo") or "").strip()
        if not code:
            continue
        out[code] = {"code": code, "name": clean_name(x.get("stockName")), "listing_date": roc_to_iso(x.get("listingDate")),
                     "index": _none_if_na(x.get("indexName")), "aum_b": num(x.get("totalAv")),
                     "holders": int(num(x.get("holders")) or 0) or None, "issuer": (x.get("issuer") or "").strip() or None}
    return out


def fetch_tpex_filter(http: Fetcher) -> dict[str, dict]:
    return parse_tpex_filter(http.post(URL_TPEX_FILTER).json())


def parse_tpex_product(js: dict) -> dict | None:
    if not js or not js.get("stockNo"):
        return None
    full = re.sub(r"\s*[（(]本基金.*$", "", (js.get("name") or "").strip())  # 去掉「(本基金之配息來源可能為收益平準金)」
    return {"cate": (js.get("etfCate") or "").strip() or None, "manager": (js.get("manager") or "").strip() or None,
            "tags": [t for t in (js.get("etfHashTags") or []) if t], "full_name": full or None,
            "issuer": (js.get("issuer") or "").strip() or None, "index": _none_if_na(js.get("underlyingIndex")),
            "listing_date": roc_to_iso(js.get("listingDate")), "short_name": (js.get("shortName") or "").strip() or None}


def fetch_tpex_product(http: Fetcher, code: str) -> dict | None:
    return parse_tpex_product(http.post(URL_TPEX_PRODUCT.format(code=code)).json())


# ---------------------------------------------------------------- 即時淨值（MIS all_etf.txt）
def parse_mis_nav(js: dict) -> tuple[str | None, dict[str, dict]]:
    """回 (資料日 YYYY-MM-DD, {code: {nav, est_nav, close, premium, units}})。
    欄位：a 代號、c 發行單位數、e 市價、f 預估淨值、g 折溢價%、h 前一營業日單位淨值、i 日期。"""
    out, dates = {}, Counter()
    for blk in (js or {}).get("a1", []) or []:
        for x in blk.get("msgArray", []) or []:
            code = str(x.get("a") or "").strip()
            if not code:
                continue
            out[code] = {"nav": num(x.get("h")), "est_nav": num(x.get("f")), "close": num(x.get("e")),
                         "premium": num(x.get("g")), "units": num(x.get("c"))}
            d = roc_to_iso(x.get("i"))
            if d:
                dates[d] += 1
    return (dates.most_common(1)[0][0] if dates else None), out


def fetch_mis_nav(http: Fetcher) -> tuple[str | None, dict[str, dict]]:
    return parse_mis_nav(http.get(URL_MIS_NAV).json())


# ---------------------------------------------------------------- MoneyDJ 基本資料（Basic0004）
_TH_TD = re.compile(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", re.S | re.I)


def parse_moneydj_basic(page: str) -> dict | None:
    kv = {}
    for k, v in _TH_TD.findall(page or ""):
        k = _strip_tags(k)
        if k and k not in kv:
            kv[k] = _strip_tags(v)
    if "ETF名稱" not in kv and "交易所代碼" not in kv:
        return None

    def date(s):
        m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})", s or "")
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None
    aum_raw = kv.get("ETF規模", "")
    aum = num(aum_raw.split("(")[0]) if aum_raw else None
    nav_raw = kv.get("ETF淨值", "")
    return {
        "name": kv.get("ETF名稱") or None, "exchange": kv.get("交易所") or None, "issuer": kv.get("發行公司") or None,
        "inception": date(kv.get("成立日期")), "listing_date": date(kv.get("上市日期")),
        "n_constituents": int(num(kv.get("成分股數")) or 0) or None,
        "aum_m": aum if aum is not None and "台幣" in aum_raw else None,  # 百萬台幣；外幣計價不換算
        "aum_ccy": (re.search(r"\(百萬([^)]*)\)", aum_raw) or [None, None])[1] if aum_raw else None,
        "target": _none_if_na(kv.get("投資標的")), "manager": _none_if_na(kv.get("經理人")),
        "region": _none_if_na(kv.get("投資區域")), "custodian": _none_if_na(kv.get("保管機構")),
        "div_freq_raw": _none_if_na(kv.get("配息頻率")), "fee_mgmt": num(kv.get("經理費(%)")),
        "fee_total": num(kv.get("總管理費用(%)")), "yield_mdj": num((kv.get("殖利率(%)") or "").split("（")[0]),
        "index": _none_if_na(kv.get("追蹤指數")), "benchmark": _none_if_na(kv.get("基準指數")),
        "nav": num(nav_raw.split("（")[0]) if nav_raw else None,
    }


def fetch_moneydj_basic(http: Fetcher, code: str) -> dict | None:
    return parse_moneydj_basic(decode_html(http.get(URL_MDJ_BASIC.format(code=code)).content))


# ---------------------------------------------------------------- MoneyDJ 配息記錄（Basic0005，近二年）
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)


def parse_moneydj_divs(page: str) -> list[dict] | None:
    """回 [{ex_date, record_date, pay_date, amount, yield_ann, ccy}]（新→舊）；頁面不對回 None，無配息回 []。
    注意 MoneyDJ「配息基準日」= 除息前一營業日（最後買進日），不是官方收益分配基準日，故 record_date 留空。"""
    if not page or "配息基準日" not in page:
        return None
    i = page.find("配息基準日")
    j = page.find("</table>", i)
    out = []
    for tr in _TR.findall(page[i:j if j > 0 else None]):
        tds = [_strip_tags(x) for x in _TD.findall(tr)]
        if len(tds) < 7:
            continue
        ex = roc_to_iso(tds[1])
        if not ex:
            continue
        out.append({"ex_date": ex, "record_date": None, "pay_date": roc_to_iso(tds[3]), "amount": num(tds[5]),
                    "yield_ann": num(tds[6]), "ccy": tds[4] or None})
    return out


def fetch_moneydj_divs(http: Fetcher, code: str) -> list[dict] | None:
    return parse_moneydj_divs(decode_html(http.get(URL_MDJ_DIV.format(code=code)).content))


# ---------------------------------------------------------------- 配息：上市 etfDiv、TWT48U；上櫃 etfExDivPopup、prepost
def _amt(s) -> float | None:
    v = num(re.sub(r"<[^>]+>", "", str(s))) if s is not None else None
    return v if v is not None and v > 0 else None


def parse_twse_etfdiv(js: dict) -> dict[str, list[dict]]:
    """證交所 ETF 分配收益（含已公告未除息；金額待公告為 None）。"""
    out: dict[str, list[dict]] = {}
    f = (js or {}).get("fields") or []
    idx = {k: i for i, k in enumerate(f)}

    def col(r, *names):
        for n in names:
            for k, i in idx.items():
                if k.startswith(n) and i < len(r):
                    return r[i]
        return None
    for r in (js or {}).get("data", []) or []:
        code = str(col(r, "證券代號") or "").strip()
        ex = roc_to_iso(col(r, "除息交易日"))
        if not code or not ex:
            continue
        out.setdefault(code, []).append({"ex_date": ex, "record_date": roc_to_iso(col(r, "收益分配基準日")),
                                         "pay_date": roc_to_iso(col(r, "收益分配發放日")),
                                         "amount": _amt(col(r, "收益分配金額")), "yield_ann": None})
    return out


def fetch_twse_etfdiv(http: Fetcher) -> dict[str, list[dict]]:
    return parse_twse_etfdiv(http.get(URL_TWSE_DIV).json())


def parse_twt48u(js: dict) -> dict[str, list[dict]]:
    """證交所除權除息預告表：只取 00 開頭的 ETF 除息列。"""
    out: dict[str, list[dict]] = {}
    for r in (js or {}).get("data", []) or []:
        if len(r) < 8:
            continue
        code = str(r[1]).strip()
        if not code.startswith("00") or "息" not in str(r[3]):
            continue
        ex = roc_to_iso(r[0])
        if ex:
            out.setdefault(code, []).append({"ex_date": ex, "record_date": None, "pay_date": None,
                                             "amount": _amt(r[7]), "yield_ann": None})
    return out


def fetch_twt48u(http: Fetcher) -> dict[str, list[dict]]:
    return parse_twt48u(http.get(URL_TWT48U).json())


def parse_tpex_prepost(js: list) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for x in js or []:
        code = (x.get("SecuritiesCompanyCode") or "").strip()
        if not code.startswith("00") or "息" not in (x.get("ExRrightsExDividend") or ""):
            continue
        ex = roc_to_iso(x.get("ExRrightsExDividendDate"))
        if ex:
            out.setdefault(code, []).append({"ex_date": ex, "record_date": None, "pay_date": None,
                                             "amount": _amt(x.get("CashDividend")), "yield_ann": None})
    return out


def fetch_tpex_prepost(http: Fetcher) -> dict[str, list[dict]]:
    return parse_tpex_prepost(http.get(URL_TPEX_PREPOST).json())


def parse_tpex_exdiv(js: list) -> list[dict]:
    out = []
    for x in js or []:
        ex = roc_to_iso(x.get("divDate"))
        if ex:
            out.append({"ex_date": ex, "record_date": roc_to_iso(x.get("inBaseDate")), "pay_date": roc_to_iso(x.get("inDate")),
                        "amount": _amt(x.get("amount")), "yield_ann": None})
    return out


def fetch_tpex_exdiv(http: Fetcher, code: str) -> list[dict]:
    return parse_tpex_exdiv(http.post(URL_TPEX_EXDIV, data={"stkNo": code, "lang": "zh-tw"}).json())


def merge_div_rows(old: list[dict], new: list[dict], prefer_new: bool = True) -> list[dict]:
    """依除息日合併；同日各欄位取非空值（prefer_new 時新來源優先）。回新→舊排序。"""
    by = {r["ex_date"]: dict(r) for r in old or [] if r.get("ex_date")}
    for r in new or []:
        if not r.get("ex_date"):
            continue
        cur = by.get(r["ex_date"])
        if cur is None:
            by[r["ex_date"]] = dict(r)
            continue
        for k, v in r.items():
            if v is None:
                continue
            if prefer_new or cur.get(k) is None:
                cur[k] = v
    return sorted(by.values(), key=lambda r: r["ex_date"], reverse=True)


# ---------------------------------------------------------------- 持股（Basic0007B）：台股列沿用 etf_holdings_src.parse，另收海外／債券列
_HOLD_ROW = re.compile(r"<td class=\"col05\">(.*?)</td>\s*<td class=\"col06\">(.*?)</td>\s*<td class=\"col07\">(.*?)</td>",
                       re.S | re.I)
_TICKER = re.compile(r"^(.*)\(([A-Za-z0-9.\-]+)\)$")


def parse_holdings(page: str, code: str) -> dict | None:
    """回 etf_holdings_src.parse 相同格式 {code,name,date,rows}，外加 others=[{name,ticker,weight,shares}]
    （海外股票、債券、期貨等無台股代號的列）。兩者皆無回 None。"""
    snap = hsrc.parse(page, code)
    others = []
    i = page.find("stable3")
    body = page[i:page.find("</table>", i)] if i >= 0 else ""
    for a, w, sh in _HOLD_ROW.findall(body):
        nm = _strip_tags(a)
        m = _TICKER.match(nm)
        ticker = m.group(2) if m else None
        if ticker and ticker.upper().endswith((".TW", ".TWO")):
            continue  # 台股列已在 rows
        shares = num(sh)
        others.append({"name": (m.group(1).strip() if m else nm), "ticker": ticker, "weight": num(w),
                       "shares": int(shares) if shares is not None else None})
    if snap is None:
        if not others:
            return None
        md = hsrc._DATE.search(page[max(0, i - 3000):] if i >= 0 else page) or hsrc._DATE.search(page)
        t = hsrc._TITLE.search(page)
        snap = {"code": code, "name": t.group(1) if t and t.group(2) == code else "",
                "date": f"{md.group(1)}-{md.group(2)}-{md.group(3)}" if md else "", "rows": []}
    snap["others"] = others
    return snap


def fetch_holdings(http: Fetcher, code: str) -> dict | None:
    return parse_holdings(decode_html(http.get(URL_MDJ_HOLD.format(code=code)).content), code)


# ---------------------------------------------------------------- 集保股權分散（1-5）
def parse_tdcc(text: str, prefix: str = "00") -> tuple[str | None, dict[str, list[dict]]]:
    """回 (資料日, {code: [{level, people, shares, pct}]})，只留代號 prefix 開頭者（ETF）。分級 16=差異調整、17=合計。"""
    out: dict[str, list[dict]] = {}
    dates = Counter()
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 6 or not row[2].strip().isdigit():
            continue
        code = row[1].strip()
        if not code.startswith(prefix):
            continue
        dates[row[0].strip()] += 1
        out.setdefault(code, []).append({"level": int(row[2]), "people": int(num(row[3]) or 0),
                                         "shares": int(num(row[4]) or 0), "pct": num(row[5]) or 0.0})
    d = dates.most_common(1)[0][0] if dates else None
    return roc_to_iso(d) if d else None, out


def fetch_tdcc(http: Fetcher) -> tuple[str | None, dict[str, list[dict]]]:
    return parse_tdcc(http.get(URL_TDCC, timeout=(10, 120)).content.decode("utf-8-sig", "replace"))


def tdcc_summary(levels: list[dict]) -> dict:
    """集保分級 → {holders, big400_pct, big1000_pct, retail_pct}。>400 張＝分級 12–15、>1000 張＝15、散戶 ≤10 張＝1–3。"""
    lv = {x["level"]: x for x in levels or []}
    holders = lv[17]["people"] if 17 in lv else sum(lv[i]["people"] for i in range(1, 16) if i in lv)

    def pct(rng):
        return round(sum(lv[i]["pct"] for i in rng if i in lv), 2)
    return {"holders": holders, "big400_pct": pct(range(12, 16)), "big1000_pct": pct([15]), "retail_pct": pct(range(1, 4))}


# ---------------------------------------------------------------- 產業別
def parse_industry(twse_js: list, tpex_js: list) -> dict[str, str]:
    out = {}
    for x in twse_js or []:
        c, ind = (x.get("公司代號") or "").strip(), (x.get("產業別") or "").strip()
        if c and ind:
            out[c] = INDUSTRY_NAMES.get(ind, ind if not ind.isdigit() else OTHER_INDUSTRY)
    for x in tpex_js or []:
        c, ind = (x.get("SecuritiesCompanyCode") or "").strip(), (x.get("SecuritiesIndustryCode") or "").strip()
        if c and ind and c not in out:
            out[c] = INDUSTRY_NAMES.get(ind, ind if not ind.isdigit() else OTHER_INDUSTRY)
    return out


def fetch_industry(http: Fetcher) -> dict[str, str]:
    a = http.get(URL_IND_TWSE, timeout=(10, 120)).json()
    b = http.get(URL_IND_TPEX, timeout=(10, 120)).json()
    return parse_industry(a, b)
