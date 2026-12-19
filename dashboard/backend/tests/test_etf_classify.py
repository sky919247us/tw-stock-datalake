"""ETF 分類規則（app/etf_classify.py，規格 §5）單元測試。輸入取自證交所 t187ap47_L／櫃買 etfFilter 實際欄位值。

  cd dashboard/backend && python -m pytest tests -q
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.etf_classify import (bond_tenor_of, classify, div_freq_from_count, div_freq_norm,  # noqa: E402
                              issuer_from_name)

DOM = "國內成分證券指數股票型基金"
FOR = "國外成分證券指數股票型基金"
LEV = "槓桿/反向指數股票型基金"
FUT = "指數股票型期貨信託基金"
ACT = "國內成分證券主動式交易所交易基金(股票)"


def C(code, name, index="", fund_type="", foreign="", cate="", tags=None, target="", region=""):
    return classify(code, name, index, fund_type, foreign, cate, tags or [], target, region)


# ---------------------------------------------------------------- 台股指數型
def test_0050_market_cap():
    r = C("0050", "元大台灣50", "臺灣50指數", DOM, "否", target="股票型")
    assert r["kinds"] == ["股票型"]
    assert r["markets"] == ["台灣"]
    assert r["themes"] == []                  # 市值型、純台灣：沒有主題，也不標「各市場」
    assert r["bond_tags"] == [] and r["bond_tenor"] is None and r["bond_credit"] is None


def test_006208():
    r = C("006208", "富邦台50", "臺灣50指數", DOM, "否")
    assert r["kinds"] == ["股票型"] and r["markets"] == ["台灣"]
    assert "高股息" not in r["themes"]


def test_0056_high_dividend():
    r = C("0056", "元大高股息", "臺灣高股息指數", DOM, "否")
    assert r["kinds"] == ["股票型"]
    assert "高股息" in r["themes"]


def test_00878_esg_high_dividend():
    r = C("00878", "國泰永續高股息", "MSCI臺灣ESG永續高股息精選30指數", DOM, "否")
    assert {"高股息", "ESG"} <= set(r["themes"])
    assert "海外成分" not in r["kinds"]


def test_00713_low_vol_high_div():
    r = C("00713", "元大台灣高息低波", "臺灣指數公司特選高股息低波動指數", DOM, "否")
    assert "高股息" in r["themes"] and r["kinds"] == ["股票型"]


def test_00900():
    r = C("00900", "富邦特選高股息30", "臺灣指數公司特選臺灣上市上櫃高股息30指數", DOM, "否")
    assert "高股息" in r["themes"]


def test_00919():
    r = C("00919", "群益台灣精選高息", "臺灣指數公司特選臺灣上市上櫃精選高息指數", DOM, "否")
    assert "高股息" in r["themes"] and r["markets"] == ["台灣"]


def test_00929_tech_and_dividend():
    r = C("00929", "復華台灣科技優息", "臺灣指數公司特選臺灣上市上櫃科技優息指數", DOM, "否")
    assert {"科技", "高股息"} <= set(r["themes"])


def test_00940_value_high_div():
    r = C("00940", "元大台灣價值高息", "臺灣指數公司特選臺灣價值高息指數", DOM, "否")
    assert "高股息" in r["themes"]


def test_00891_semiconductor_domestic_nyse_index():
    # 指數商是 NYSE，但投資台股：不能因「NYSE」被標成美國／海外成分
    r = C("00891", "中信關鍵半導體", "NYSE FactSet 臺灣ESG永續關鍵半導體指數", DOM, "否")
    assert {"半導體", "ESG"} <= set(r["themes"])
    assert r["markets"] == ["台灣"]
    assert "海外成分" not in r["kinds"]


# ---------------------------------------------------------------- 主動式
def test_00981A_active():
    r = C("00981A", "主動統一台股增長", "不適用", ACT, "否")
    assert r["kinds"] == ["股票型", "主動式"]
    assert r["markets"] == ["台灣"]


def test_active_bond_suffix_D():
    r = C("00981D", "主動中信非投等債", "無", cate="債券及固定收益ETF")
    assert "主動式" in r["kinds"] and "債券型" in r["kinds"]
    assert r["bond_credit"] == "非投資等級"


# ---------------------------------------------------------------- 槓桿反向／期貨
def test_00631L_leveraged():
    r = C("00631L", "元大台灣50正2", "臺灣50指數", LEV, "否", target="槓桿股票")
    assert "槓桿反向" in r["kinds"]
    assert "股票型" not in r["kinds"]  # 「指數股票型」是 ETF 通稱，不代表股票型


def test_00632R_inverse():
    r = C("00632R", "元大台灣50反1", "臺灣50指數單日反向1倍報酬", LEV, "否", target="反向股票")
    assert r["kinds"] == ["槓桿反向"]
    assert r["markets"] == ["台灣"]


def test_00635U_gold_futures():
    r = C("00635U", "期元大S&P黃金", "標普高盛黃金ER指數", FUT, "是")
    assert "期貨型" in r["kinds"] and "海外成分" in r["kinds"]
    assert "黃金原物料" in r["themes"]
    assert "美國" not in r["markets"]  # S&P GSCI 黃金不是美股


def test_00642U_oil_futures():
    r = C("00642U", "期元大S&P石油", "標普高盛原油增強超額回報指數", FUT, "是")
    assert "期貨型" in r["kinds"] and "黃金原物料" in r["themes"]


# ---------------------------------------------------------------- 海外
def test_00712_reits():
    r = C("00712", "復華富時不動產", "富時NAREIT抵押權型不動產投資信託指數", FOR, "是")
    assert "REITs" in r["themes"]
    assert "海外成分" in r["kinds"]


def test_00757_fang():
    r = C("00757", "統一FANG+", "NYSE FANG+ Index", FOR, "是")
    assert "科技" in r["themes"]
    assert r["markets"] == ["美國"]
    assert r["kinds"] == ["股票型", "海外成分"]


def test_00830_sox():
    r = C("00830", "國泰費城半導體", "美國費城半導體指數", FOR, "是")
    assert "半導體" in r["themes"] and "美國" in r["markets"]
    assert "AI" not in r["themes"]


def test_00893_ev():
    r = C("00893", "國泰智能電動車", "NYSE FactSet 全球智能電動車指數", FOR, "是")
    assert "電動車" in r["themes"]
    assert r["markets"] == ["全球"]


def test_ai_word_boundary():
    # 「TAIEX」不可被當成 AI；中文名有 AI 才算
    assert "AI" not in C("0050X", "測試台灣加權", "TAIEX Total Return")["themes"]
    assert "AI" in C("00952", "凱基台灣AI 50", "臺灣指數公司特選臺灣上市上櫃FactSet優選AI 50指數", DOM, "否")["themes"]


def test_china_excluded_phrase():
    r = C("00710B", "復華彭博非投等債", "彭博1至5年期美元高收益債券(不含中國)發行量五成指數", FOR, "是")
    assert "中國" not in r["markets"]
    assert r["bond_credit"] == "非投資等級"


# ---------------------------------------------------------------- 債券
def test_00679B_treasury_20y():
    r = C("00679B", "元大美債20年", "ICE美國政府20+年期債券指數", cate="債券及固定收益ETF", tags=["主權債", "20年期以上債"])
    assert r["kinds"] == ["債券型", "海外成分"]
    assert "債券類" in r["themes"] and "美國" in r["markets"]
    assert {"美債", "主權債"} <= set(r["bond_tags"])
    assert r["bond_tenor"] == "20年以上"
    assert r["bond_credit"] == "政府公債"


def test_bond_investment_grade_corp():
    r = C("00937B", "群益ESG投等債20+", "ICE ESG 20年期以上BBB級成熟市場大型美元公司債指數",
          cate="債券及固定收益ETF", tags=["ESG", "投資等級債", "20年期以上債"])
    assert r["bond_credit"] == "投資等級"
    assert {"公司債", "投資等級"} <= set(r["bond_tags"])
    assert "非投資等級" not in r["bond_tags"]
    assert r["bond_tenor"] == "20年以上"
    assert "ESG" in r["themes"] and "債券類" in r["themes"]


def test_bond_high_yield():
    r = C("00945B", "凱基美國非投等債", "彭博美國企業非投資等級1-5年Ba至B債券指數", FOR, "是")
    assert r["bond_credit"] == "非投資等級"
    assert "投資等級" not in r["bond_tags"]   # 「非投資等級」不能同時被當成投資等級
    assert r["bond_tenor"] == "5年以下"


def test_financial_bond_not_finance_theme():
    r = C("00724B", "群益投資級金融債", "ICE BofA 10年期以上美元金融債指數", cate="債券及固定收益ETF")
    assert "金融" not in r["themes"]          # 金融債歸債券類，不進「金融」主題
    assert "金融債" in r["bond_tags"]
    assert r["bond_tenor"] == "10年以上"


def test_us_corporate_named_meidai_is_not_treasury():
    r = C("00853B", "統一美債10年Aa-A", "彭博10年期以上Aa至A級美元優質公司債券指數", cate="債券及固定收益ETF")
    assert "美債" not in r["bond_tags"] and "主權債" not in r["bond_tags"]
    assert r["bond_credit"] == "投資等級"


@pytest.mark.parametrize("name,index,expect", [
    ("富邦美債1-3", "富時美國政府債券1-3年期指數", "5年以下"),
    ("元大美債7-10", "ICE美國政府7-10年期債券指數", "5-10年"),
    ("台新投等債15+", "富時15年期以上投資等級債券指數", "10年以上"),
    ("凱基美債25+", "彭博25年期以上美國公債指數", "20年以上"),
    ("國泰US短期公債", "彭博美國短期公債收益指數", "5年以下"),
    ("復華新興企業債", "彭博新興市場美元精選信用債券指數", None),
])
def test_bond_tenor(name, index, expect):
    assert bond_tenor_of(name, index, None, ["債券型"]) == expect


def test_balanced_not_bond():
    r = C("00981T", "平衡凱基雙核收息", "臺灣指數公司 ICE雙核債股平衡指數", "國外成分證券平衡型指數股票型基金", "是")
    assert "平衡型" in r["kinds"] and "債券型" not in r["kinds"]


def test_preferred_stock():
    assert "特別股" in C("00717", "富邦美國特別股", "標普美國特別股指數", FOR, "是")["themes"]


def test_unknown_stays_unlabelled():
    # 判不出就不標：沒有任何線索時不硬分
    r = C("00999X", "測試基金", "")
    assert r["kinds"] == [] and r["themes"] == [] and r["markets"] == []


# ---------------------------------------------------------------- 其他輔助
def test_issuer_from_name():
    assert issuer_from_name("國泰台股動能高息主動式ETF證券投資信託基金") == "國泰投信"
    assert issuer_from_name("", "主動統一台股增長") == "統一投信"
    assert issuer_from_name("", "期元大S&P黃金") == "元大投信"
    assert issuer_from_name("", "FT臺灣Smart") == "富蘭克林華美投信"
    assert issuer_from_name("", "無名基金") is None


def test_div_freq():
    assert div_freq_norm("月配") == "月配"
    assert div_freq_norm("雙月配") == "雙月配"
    assert div_freq_norm("半年配") == "半年配"
    assert div_freq_norm("季配") == "季配"
    assert div_freq_norm("") is None
    assert div_freq_from_count(12) == "月配" and div_freq_from_count(4) == "季配" and div_freq_from_count(0) is None


def test_sector_target_counts_as_equity():
    # MoneyDJ 投資標的是「資訊科技股」等產業別時也算股票型（規格的「moneydj_target=股票型」擴充）
    r = C("0052", "富邦科技", "臺灣資訊科技指數", DOM, "否", target="資訊科技股")
    assert r["kinds"] == ["股票型"] and "科技" in r["themes"]
    assert "股票型" not in C("00635U", "期元大S&P黃金", "標普高盛黃金ER指數", FUT, "是", target="貴重金屬")["kinds"]


def test_each_market_only_for_overseas():
    assert "各市場" not in C("0056", "元大高股息", "臺灣高股息指數", DOM, "否")["themes"]
    assert "各市場" in C("00646", "元大S&P500", "標普500指數", FOR, "是")["themes"]
    assert "各市場" in C("009828", "中信台日韓PCB", "NYSE TIP台日韓PCB指數", FOR, "是")["themes"]
