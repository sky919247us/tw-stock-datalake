"""ETF 分類規則（docs/ETF總覽規格.md §5）：純函式＋關鍵字常數。規則表只放這裡，前端不另寫一份。

輸入：code、name、index、fund_type、foreign、tpex_cate、tpex_tags、moneydj_target（＋選填 region＝MoneyDJ 投資區域）。
輸出：kinds、themes、markets、bond_tags、bond_tenor、bond_credit。
原則：依「名稱＋追蹤指數＋官方基金類型＋TPEx 標籤」判定；判不出就不標（不硬分）。
"""
from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------- 常數（規則表）
KINDS = ["股票型", "債券型", "主動式", "槓桿反向", "期貨型", "平衡型", "海外成分"]

LEV_KW = ["正2", "正二", "反1", "反一", "槓桿", "反向", "2X", "-1X"]
BALANCED_KW = ["平衡", "多重資產", "收益組合", "多資產"]

# 投資方向（themes）：依序比對 名稱＋指數＋TPEx 標籤；一檔可多個。
# 產業類主題（SECTOR_THEMES）不套用在債券型，避免「金融債」「電信債」被歸到股票產業；債券的產業別改放 bond_tags。
THEME_RULES: list[tuple[str, list[str]]] = [
    ("AI", ["AI", "人工智慧", "機器人"]),
    ("半導體", ["半導體", "晶片", "晶圓", "IC設計", "SOX"]),
    ("科技", ["科技", "電子", "資訊", "5G", "網通", "網路", "資安", "雲端", "軟體", "元宇宙", "FANG", "通訊", "電信"]),
    ("電力基建", ["電力", "電網", "基建", "基礎建設", "公用事業"]),
    ("金融", ["金融", "銀行", "保險", "金控"]),
    ("高股息", ["高股息", "高息", "股息", "股利", "收益", "優息", "配息", "填息", "入息", "息收", "收息", "鑫收"]),
    ("ESG", ["ESG", "永續", "低碳", "淨零", "公司治理", "氣候"]),
    ("電動車", ["電動車", "電動", "車用", "智能車", "自駕", "未來車"]),
    ("醫療生技", ["醫療", "生技", "健康", "醫藥", "製藥", "生物科技"]),
    ("綠能", ["綠能", "潔淨能源", "乾淨能源", "太陽能", "氫能", "風電", "再生能源", "新能源", "綠電"]),
    ("航太衛星", ["航太", "衛星", "太空", "國防", "軍工"]),
    ("REITs", ["REIT", "REITS", "不動產", "房地產", "地產"]),
    ("黃金原物料", ["黃金", "白銀", "原油", "石油", "布蘭特", "天然氣", "原物料", "礦業", "金礦", "商品", "黃豆", "小麥",
                "玉米", "農產品", "銅"]),
    ("特別股", ["特別股"]),
]
SECTOR_THEMES = {"AI", "半導體", "科技", "電力基建", "金融", "高股息", "電動車", "醫療生技", "綠能", "航太衛星"}
FIN_BOND_EXCLUDE = ["金融債"]  # 「金融」主題排除金融債
THEMES = [t for t, _ in THEME_RULES[:-1]] + ["各市場", "債券類", "特別股"]  # 前端顯示順序（規格 §5；各市場＝markets 含台灣以外的市場）

# 各市場子標籤：強關鍵字（國名）一律採用；弱關鍵字（指數商／交易所名）在原物料 ETF 不採用（S&P 黃金不是美股）
MARKET_RULES: list[tuple[str, list[str], list[str]]] = [
    ("台灣", ["台灣", "臺灣", "台股", "臺股", "櫃買", "富櫃", "台50", "臺50", "MSCI台灣", "台日", "臺日", "台韓", "臺韓",
            "台美", "臺美"], ["TAIEX"]),
    ("美國", ["美國", "美股", "美債", "北美", "美"],
     ["S&P", "標普", "道瓊", "NASDAQ", "那斯達克", "納斯達克", "費城", "FANG", "NYSE"]),
    ("中國", ["中國", "大陸", "陸股", "A股", "滬深", "上證", "上証", "深證", "深証", "中證", "中証", "中概", "A50"], []),
    ("香港", ["香港", "港股", "恒生", "恆生", "H股"], []),
    ("日本", ["日本", "日股", "日圓", "東京", "台日", "臺日", "日韓"], ["日經", "東證", "東証", "TOPIX"]),
    ("印度", ["印度"], ["NIFTY", "SENSEX"]),
    ("越南", ["越南"], []),
    ("歐洲", ["歐洲", "歐元", "德國", "英國", "法國", "歐盟"], ["STOXX"]),
    ("韓國", ["韓國", "韓"], ["KOSPI"]),
    ("亞洲", ["亞洲", "亞太", "東協", "東南亞"], []),
    ("澳洲", ["澳洲", "澳幣"], []),
    ("新興市場", ["新興"], ["EMERGING"]),
    ("全球", ["全球", "世界", "已開發", "成熟市場"], ["ACWI", "WORLD", "GLOBAL"]),
]
MARKET_EXCLUDE = ["華美", "美元", "臺灣指數公司", "台灣指數公司"]  # 品牌／計價幣別／指數公司名，不代表投資市場
# 排除字樣：「(不含中國)」「未含電子股」「(中國除外)」「中國以外新興市場」
_NOT_INCL = re.compile(r"[不未]含[^\s)）]*|[一-鿿]{1,6}除外|中國以外")

# 債券類子標籤（只套用在債券型）
BOND_TAG_RULES: list[tuple[str, list[str]]] = [
    ("美債", ["美債", "美國公債", "美國政府", "美國國庫", "US TREASURY", "US短期公債"]),
    ("公司債", ["公司債", "企業債", "銀行債", "金融債", "電信債", "科技債", "能源債", "醫療債", "公用事業債", "IG債"]),
    ("投資等級", ["投資等級", "投資級", "投等", "IG", "BBB", "A級", "AAA", "AA", "A3", "A等級", "高評級", "高評等"]),
    ("非投資等級", ["非投資等級", "非投等", "高收益", "HIGH YIELD"]),
    ("新興市場債", ["新興市場債", "新興債", "新興市場"]),
    ("主權債", ["主權", "政府債", "公債", "國債", "美債", "美國政府"]),
    ("金融債", ["金融", "銀行"]),
    ("電信債", ["電信", "通訊"]),
    ("科技債", ["科技"]),
    ("能源債", ["能源"]),
    ("醫療債", ["醫療", "製藥", "健康"]),
    ("公用事業債", ["公用事業", "公共事業", "電能"]),
    ("中國債", ["中國", "人民幣", "政金"]),
    ("全球債", ["全球"]),
]
NON_IG_KW = ["非投資等級", "非投等"]  # 先移除再判斷「投資等級」

BOND_TENORS = ["5年以下", "5-10年", "10年以上", "20年以上"]
BOND_CREDITS = ["政府公債", "投資等級", "非投資等級"]

# 發行公司：名稱品牌字頭 → 投信全名（MoneyDJ／TPEx 沒給時的備援）
ISSUER_BRANDS: list[tuple[str, str]] = [
    ("華南永昌", "華南永昌投信"), ("富蘭克林", "富蘭克林華美投信"), ("FT", "富蘭克林華美投信"), ("第一金", "第一金投信"),
    ("元大", "元大投信"), ("富邦", "富邦投信"), ("國泰", "國泰投信"), ("群益", "群益投信"), ("中信", "中國信託投信"),
    ("中國信託", "中國信託投信"), ("復華", "復華投信"), ("永豐", "永豐投信"), ("凱基", "凱基投信"), ("統一", "統一投信"),
    ("野村", "野村投信"), ("兆豐", "兆豐投信"), ("台新", "台新投信"), ("新光", "新光投信"), ("大華", "大華銀投信"),
    ("街口", "街口投信"), ("匯豐", "匯豐投信"), ("摩根", "摩根投信"), ("安聯", "安聯投信"), ("聯博", "聯博投信"),
    ("柏瑞", "柏瑞投信"), ("路博邁", "路博邁投信"), ("瀚亞", "瀚亞投信"), ("合庫", "合庫投信"), ("保德信", "保德信投信"),
    ("國票", "國票投信"), ("宏利", "宏利投信"), ("貝萊德", "貝萊德投信"), ("鋒裕匯理", "鋒裕匯理投信"), ("景順", "景順投信"),
    ("台灣人壽", "台灣人壽"), ("日盛", "日盛投信"), ("康和", "康和投信"), ("玉山", "玉山投信"), ("施羅德", "施羅德投信"),
    ("富達", "富達投信"),
]

_ASCII_WORD = re.compile(r"^[A-Z0-9+&. -]+$")


# ---------------------------------------------------------------- 工具
def norm(s) -> str:
    """全形轉半形、去 HTML 實體殘留、轉大寫（英文關鍵字不分大小寫）。"""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).replace("&AMP;", "&").replace("&amp;", "&")
    return s.upper()


def _has(text: str, kw: str) -> bool:
    """英文關鍵字要求前後不是英文字母（避免 TAIEX 命中 AI）；中文直接子字串。"""
    if _ASCII_WORD.match(kw) and kw[:1].isalpha():
        return re.search(rf"(?<![A-Z]){re.escape(kw)}(?![A-Z])", text) is not None
    return kw in text


def _any(text: str, kws) -> bool:
    return any(_has(text, k) for k in kws)


def _strip(text: str, words) -> str:
    for w in words:
        text = text.replace(w, " ")
    return text


# ---------------------------------------------------------------- kinds
EQUITY_TARGETS = {"股票型", "指數型股票", "新能源", "生物科技", "市場指數"}


def is_equity_target(tgt: str) -> bool:
    """MoneyDJ「投資標的」除了「股票型」還有產業別（資訊科技股、電信股、金融股…），皆視為股票型；槓桿／反向除外。"""
    tgt = norm(tgt)
    if not tgt or tgt.startswith(("槓桿", "反向")):
        return False
    return tgt in EQUITY_TARGETS or tgt.endswith(("股", "股票"))


def kinds_of(code: str, name: str = "", index: str = "", fund_type: str = "", foreign: str = "",
             tpex_cate: str = "", tpex_tags=None, moneydj_target: str = "", markets=None) -> list[str]:
    code = (code or "").upper().strip()
    nm, ix, ft, cate, tgt = norm(name), norm(index), norm(fund_type), norm(tpex_cate), norm(moneydj_target)
    tags = norm(" ".join(tpex_tags or []))
    suffix = code[-1:] if code[-1:].isalpha() else ""
    out = set()
    if suffix in ("A", "D") or "主動式" in ft or nm.startswith("主動"):
        out.add("主動式")
    if _any(nm, LEV_KW) or "槓桿" in ft or "反向" in ft or suffix in ("L", "R") or tgt.startswith(("槓桿", "反向")):
        out.add("槓桿反向")
    if "期貨" in ft or "期貨" in nm or "期貨" in ix or suffix == "U" or nm.startswith("期"):
        out.add("期貨型")
    balanced = suffix == "T" or _any(ft + " " + nm, BALANCED_KW) or "多資產" in tags or "平衡" in tgt
    if balanced:
        out.add("平衡型")
    if suffix in ("B", "D") or "債" in ft or "債" in cate or "債" in tgt or (not balanced and ("債" in nm or "債" in ix)):
        out.add("債券型")
    ft_wo_etf = ft.replace("指數股票型", "")  # 「指數股票型基金」是 ETF 的中文通稱，不代表投資股票
    if "股票" in ft_wo_etf:
        out.add("股票型")
    elif not out & {"債券型", "期貨型", "平衡型"}:
        if is_equity_target(tgt):
            out.add("股票型")
        elif not tgt and "槓桿反向" not in out:
            # MoneyDJ 尚未抓到時的備援：官方類型為「成分證券指數股票型」或 TPEx 類別為股票類，且非原物料／不動產
            txt = nm + " " + ix
            if ("成分證券" in ft or "成份" in ft or ("股" in cate and "債" not in cate)) and \
                    not _any(txt, dict(THEME_RULES)["黃金原物料"] + dict(THEME_RULES)["REITs"]):
                out.add("股票型")
    if foreign == "是" or "國外成分" in ft or "國外成份" in ft or "境外" in ft or any(m != "台灣" for m in (markets or [])):
        out.add("海外成分")
    return [k for k in KINDS if k in out]


# ---------------------------------------------------------------- markets
def markets_of(name: str = "", index: str = "", foreign: str = "", tpex_tags=None, region: str = "",
               fund_type: str = "") -> list[str]:
    nm, ix, rg, ft = norm(name), norm(index), norm(region), norm(fund_type)
    tags = norm(" ".join(tpex_tags or []))
    text = _NOT_INCL.sub(" ", _strip(" ".join([nm, ix, tags, rg]), MARKET_EXCLUDE))
    commodity = _any(nm + " " + ix, dict(THEME_RULES)["黃金原物料"])
    out = [mk for mk, strong, _ in MARKET_RULES if _any(text, strong)]
    if not out and not commodity:  # 弱關鍵字（指數商／交易所名）只在沒有國名時才採用
        out = [mk for mk, _, weak in MARKET_RULES if _any(text, weak)]
    if foreign == "否" or "國內成分" in ft or "國內成份" in ft:
        if "台灣" not in out:
            out.insert(0, "台灣")
    return out


# ---------------------------------------------------------------- themes
def themes_of(name: str = "", index: str = "", tpex_tags=None, kinds=None, markets=None) -> list[str]:
    kinds = kinds or []
    text = _NOT_INCL.sub(" ", " ".join([norm(name), norm(index), norm(" ".join(tpex_tags or []))]))
    is_bond = "債券型" in kinds
    out = []
    for theme, kws in THEME_RULES:
        if is_bond and theme in SECTOR_THEMES:
            continue
        t = _strip(text, FIN_BOND_EXCLUDE) if theme == "金融" else text
        if _any(t, kws):
            out.append(theme)
    if any(m != "台灣" for m in (markets or [])):  # 純台灣市場不標「各市場」
        out.append("各市場")
    if is_bond:
        out.append("債券類")
    return [t for t in THEMES if t in out]


# ---------------------------------------------------------------- 債券子標籤／年期／信用
def bond_tags_of(name: str = "", index: str = "", tpex_tags=None, kinds=None) -> list[str]:
    if "債券型" not in (kinds or []):
        return []
    text = _NOT_INCL.sub(" ", " ".join([norm(name), norm(index), norm(" ".join(tpex_tags or []))]))
    corp = _any(text, dict(BOND_TAG_RULES)["公司債"])
    out = []
    for tag, kws in BOND_TAG_RULES:
        t = _strip(text, NON_IG_KW) if tag == "投資等級" else text
        if corp and tag in ("美債", "主權債"):  # 「美債10年Aa-A」其實是美國公司債：公司債只在明寫公債／政府時才加美債、主權債
            kws = [k for k in kws if k not in ("美債",)]
        if _any(t, kws):
            out.append(tag)
    return out


_RANGE = re.compile(r"(\d{1,2})\s*[-~至到]\s*(\d{1,2})(?!\d)")
_PLUS = re.compile(r"(\d{1,2})\s*(?:\+|年期以上|年以上)")
_SINGLE = re.compile(r"(?<![\d.])(\d{1,2})\s*年")


def bond_tenor_of(name: str = "", index: str = "", tpex_tags=None, kinds=None) -> str | None:
    """債券年期：5年以下／5-10年／10年以上／20年以上；判不出回 None。"""
    if "債券型" not in (kinds or []):
        return None
    for text in (norm(name), norm(index), norm(" ".join(tpex_tags or []))):
        if not text:
            continue
        m = _RANGE.search(text)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a < b <= 40:
                return "5年以下" if b <= 5 else "5-10年" if b <= 10 else "20年以上" if a >= 20 else "10年以上"
        m = _PLUS.search(text)
        if m:
            n = int(m.group(1))
            return "20年以上" if n >= 20 else "10年以上" if n >= 10 else "5-10年" if n >= 5 else "5年以下"
        m = _SINGLE.search(text)
        if m:
            n = int(m.group(1))
            if 0 < n <= 50:
                return "20年以上" if n >= 20 else "10年以上" if n >= 10 else "5-10年" if n > 5 else "5年以下"
        if "短期" in text or "短天期" in text:
            return "5年以下"
    return None


def bond_credit_of(bond_tags) -> str | None:
    tags = bond_tags or []
    if "非投資等級" in tags:
        return "非投資等級"
    if "投資等級" in tags:
        return "投資等級"
    if "美債" in tags or "主權債" in tags:
        return "政府公債"
    return None


# ---------------------------------------------------------------- 總入口
def classify(code: str, name: str = "", index: str = "", fund_type: str = "", foreign: str = "",
             tpex_cate: str = "", tpex_tags=None, moneydj_target: str = "", region: str = "") -> dict:
    """回 {kinds, themes, markets, bond_tags, bond_tenor, bond_credit}。"""
    index = "" if norm(index) in ("不適用", "N/A", "無") else index
    mk = markets_of(name, index, foreign, tpex_tags, region, fund_type)
    kinds = kinds_of(code, name, index, fund_type, foreign, tpex_cate, tpex_tags, moneydj_target, markets=mk)
    btags = bond_tags_of(name, index, tpex_tags, kinds)
    return {"kinds": kinds, "themes": themes_of(name, index, tpex_tags, kinds, mk), "markets": mk,
            "bond_tags": btags, "bond_tenor": bond_tenor_of(name, index, tpex_tags, kinds),
            "bond_credit": bond_credit_of(btags) if "債券型" in kinds else None}


def issuer_from_name(*names: str) -> str | None:
    """由基金中文名稱／簡稱的品牌字頭推發行公司（去掉「主動」「期」前綴）；判不出回 None。"""
    for n in names:
        s = unicodedata.normalize("NFKC", n or "").strip()
        for pre in ("主動", "期"):
            if s.startswith(pre):
                s = s[len(pre):]
        for brand, full in ISSUER_BRANDS:
            if full and s.upper().startswith(brand.upper()):
                return full
    return None


DIV_FREQ_PER_YEAR = {"月配": 12, "雙月配": 6, "季配": 4, "半年配": 2, "年配": 1}


def div_freq_norm(s: str | None) -> str | None:
    """MoneyDJ 配息頻率文字 → 月配/雙月配/季配/半年配/年配/不配息；空白或不認得回 None。"""
    s = norm(s).replace(" ", "")
    if not s or s in ("N/A", "-", "--"):
        return None
    if "不配" in s or "無配" in s:
        return "不配息"
    for k in ("雙月", "半年", "月", "季", "年"):
        if k in s:
            return {"雙月": "雙月配", "半年": "半年配", "月": "月配", "季": "季配", "年": "年配"}[k]
    return None


def div_freq_from_count(n_365: int) -> str | None:
    """近 365 天除息次數推配息頻率。"""
    if n_365 >= 10:
        return "月配"
    if n_365 >= 5:
        return "雙月配"
    if n_365 >= 3:
        return "季配"
    if n_365 == 2:
        return "半年配"
    if n_365 == 1:
        return "年配"
    return None
