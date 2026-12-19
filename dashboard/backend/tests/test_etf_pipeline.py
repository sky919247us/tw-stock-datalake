"""ETF 總覽管線的純函式測試（解析器與計算；不連網）。"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import etf_sources as S  # noqa: E402
import precompute_etf as P  # noqa: E402


def test_roc_and_num():
    assert S.roc_to_iso("1151204") == "2026-12-04"
    assert S.roc_to_iso("115年12月04日") == "2026-12-04"
    assert S.roc_to_iso("20261204") == "2026-12-04"
    assert S.roc_to_iso("2017.01.17") == "2017-01-17"
    assert S.roc_to_iso("") is None
    assert S.num("1,510.42") == 1510.42 and S.num("N/A") is None and S.num("0.22 (含 0.07 非管理費用)") == 0.22


def test_clean_name():
    assert S.clean_name("期元大S&amp;P黃金(原名：元大S&amp;P黃金)") == "期元大S&P黃金"


def test_parse_moneydj_basic():
    page = """<table><tr><th class="al">ETF名稱</th><td class="al">元大台灣50</td><th>交易所代碼</th><td>0050</td></tr>
    <tr><th>發行公司</th><td class="al"><a href="#">元大投信</a></td></tr>
    <tr><th>成立日期</th><td class="al">2003/06/25（已成立<B>24</B>年）</td></tr>
    <tr><th>ETF規模</th><td>2,440,648.31(百萬台幣)(2026/12/18)</td></tr>
    <tr><th>投資標的</th><td><a>股票型</a></td><th>配息頻率</th><td>半年配</td></tr>
    <tr><th>經理費(%)</th><td>0.15</td><th>總管理費用(%)</th><td>0.22 (含 0.07 非管理費用)</td></tr>
    <tr><th>追蹤指數</th><td>臺灣50指數</td></tr></table>"""
    b = S.parse_moneydj_basic(page)
    assert b["issuer"] == "元大投信" and b["inception"] == "2003-06-25"
    assert b["aum_m"] == 2440648.31 and b["target"] == "股票型" and b["div_freq_raw"] == "半年配"
    assert b["fee_mgmt"] == 0.15 and b["fee_total"] == 0.22 and b["index"] == "臺灣50指數"
    assert S.parse_moneydj_basic("<html>維護中</html>") is None


def test_parse_moneydj_divs():
    page = """<table><thead><tr><th>配息基準日</th><th>除息日</th><th>登記日</th><th>發放日</th><th>幣別</th>
    <th>配息總額</th><th>年化配息率(%)</th></tr></thead><tbody>
    <tr class="even"><td>2026/11/19</td><td>2026/11/20</td><td>&nbsp;</td><td>2026/12/11</td><td>台幣</td>
    <td>0.280000</td><td>4.23</td></tr></tbody></table>"""
    rows = S.parse_moneydj_divs(page)
    assert rows == [{"ex_date": "2026-11-20", "record_date": None, "pay_date": "2026-12-11", "amount": 0.28,
                     "yield_ann": 4.23, "ccy": "台幣"}]
    assert S.parse_moneydj_divs("no table") is None


def test_parse_mis_nav():
    js = {"a1": [{"msgArray": [{"a": "0050", "c": 27060500000, "e": 90.0, "f": 90.19, "g": -0.21, "h": "89.5500",
                                "i": "20261218"}]}, {"msgArray": None}]}
    d, m = S.parse_mis_nav(js)
    assert d == "2026-12-18"
    assert m["0050"] == {"nav": 89.55, "est_nav": 90.19, "close": 90.0, "premium": -0.21, "units": 27060500000.0}


def test_parse_twse_etfdiv_pending_amount():
    js = {"fields": ["證券代號", "證券簡稱", "除息交易日", "收益分配基準日", "收益分配發放日", "收益分配金額 (每1受益權益單位)"],
          "data": [["00400A", "x", "116年01月07日", "116年01月13日", "116年02月02日", None],
                   ["0050", "x", "115年07月21日", "115年07月27日", "115年08月10日", "0.6"]]}
    out = S.parse_twse_etfdiv(js)
    assert out["00400A"][0]["amount"] is None and out["00400A"][0]["ex_date"] == "2027-01-07"
    assert out["0050"][0] == {"ex_date": "2026-07-21", "record_date": "2026-07-27", "pay_date": "2026-08-10",
                              "amount": 0.6, "yield_ann": None}


def test_merge_div_rows():
    old = [{"ex_date": "2026-11-20", "record_date": None, "pay_date": "2026-12-11", "amount": 0.28, "yield_ann": 4.23}]
    new = [{"ex_date": "2026-11-20", "record_date": "2026-11-28", "pay_date": "2026-12-11", "amount": 0.28, "yield_ann": None},
           {"ex_date": "2027-01-07", "record_date": None, "pay_date": None, "amount": None, "yield_ann": None}]
    m = S.merge_div_rows(old, new)
    assert [r["ex_date"] for r in m] == ["2027-01-07", "2026-11-20"]
    assert m[1]["record_date"] == "2026-11-28" and m[1]["yield_ann"] == 4.23


def test_parse_tdcc_and_summary():
    csv_text = "﻿資料日期,證券代號,持股分級,人數,股數,占集保庫存數比例%\n" + "\n".join(
        f"20261218,0050  ,{lv},{10 * lv},{1000 * lv},{pct}" for lv, pct in
        [(1, 5.0), (2, 10.0), (3, 5.0), (12, 10.0), (15, 30.0), (17, 100.0)]) + "\n20261218,2330  ,17,9,9,100.00\n"
    d, m = S.parse_tdcc(csv_text)
    assert d == "2026-12-18" and list(m) == ["0050"]
    s = S.tdcc_summary(m["0050"])
    assert s == {"holders": 170, "big400_pct": 40.0, "big1000_pct": 30.0, "retail_pct": 20.0}


def test_parse_holdings_overseas_rows():
    page = """<div>資料日期：2026/12/17</div><table id="x_stable3"><tbody>
    <tr><td class="col05"><a href='/x'>NVIDIA(NVDA.US)</a></td><td class="col06">8.47</td><td class="col07">1,458,947</td></tr>
    <tr><td class="col05">US TREASURY N/B 4.75% 05/15/2055</td><td class="col06">5.78</td><td class="col07">N/A</td></tr>
    </tbody></table>"""
    snap = S.parse_holdings(page, "00830")
    assert snap["rows"] == [] and snap["date"] == "2026-12-17"
    assert snap["others"][0] == {"name": "NVIDIA", "ticker": "NVDA.US", "weight": 8.47, "shares": 1458947}
    assert snap["others"][1]["ticker"] is None and snap["others"][1]["shares"] is None


def test_price_stats_split_and_returns():
    # 前 200 天 100 元、分割 1:4 後 25 元並上漲到 30：分割不算跌，純價格報酬 +20%
    rows, d = [], __import__("datetime").date(2025, 12, 1)
    for i in range(400):
        day = (d + __import__("datetime").timedelta(days=i)).isoformat()
        c = 100.0 if i < 200 else 25.0 + 5.0 * (i - 200) / 199
        rows.append((day, c, 1_000_000))
    st = P.price_stats(rows, rows[-1][0])
    assert st["close"] == 30.0 and st["volume_lots"] == 1000
    assert abs(st["ret_1y"] - 20.0) < 1.0
    assert st["vol_1y"] is not None and st["vol_1y"] < 5


def test_div_stats():
    rows = [{"ex_date": "2027-01-10", "amount": 0.3}, {"ex_date": "2026-10-01", "amount": 0.25},
            {"ex_date": "2026-07-01", "amount": 0.25}, {"ex_date": "2026-04-01", "amount": 0.25},
            {"ex_date": "2026-01-05", "amount": 0.25}, {"ex_date": "2025-10-01", "amount": 0.25}]
    s = P.div_stats(rows, 20.0, "2026-12-17", None, True, 5)
    assert s["div_freq"] == "季配" and s["div_ttm"] == 1.0 and s["yield_ttm"] == 5.0
    assert s["last_div"] == 0.3 and s["est_yield"] == 6.0  # 0.3×4/20
    assert P.div_stats([], 10.0, "2026-12-17", None, True, 5)["div_freq"] == "不配息"
    assert P.div_stats([], 10.0, "2026-12-17", None, False, 0.2)["div_freq"] == "未標示"


def test_snap_changes():
    prev = {"date": "2026-12-17", "rows": [{"code": "2330", "name": "台積電", "shares": 1_000_000, "lots": 1000, "weight": 50},
                                           {"code": "2317", "name": "鴻海", "shares": 500_000, "lots": 500, "weight": 10}]}
    cur = {"date": "2026-12-18", "rows": [{"code": "2330", "name": "台積電", "shares": 1_200_000, "lots": 1200, "weight": 52},
                                          {"code": "2454", "name": "聯發科", "shares": 10_000, "lots": 10, "weight": 3}]}
    ch = P.snap_changes(prev, cur)
    assert ch["prev_date"] == "2026-12-17" and ch["date"] == "2026-12-18"
    assert [x["code"] for x in ch["added"]] == ["2454"] and [x["code"] for x in ch["removed"]] == ["2317"]
    assert ch["increased"][0]["delta_lots"] == 200 and ch["decreased"] == []
    assert P.snap_changes(cur, cur) is None


def test_nav_series_backfills_official_nav():
    snaps = {"2026-12-17": {"0050": {"nav": 88.0, "est_nav": 89.0, "close": 89.5, "premium": 0.56}},
             "2026-12-18": {"0050": {"nav": 89.55, "est_nav": 90.19, "close": 90.0, "premium": -0.21}}}
    s = P.nav_series("0050", snaps, ["2026-12-16", "2026-12-17", "2026-12-18"])
    assert s[0] == {"date": "2026-12-17", "nav": 89.55, "close": 89.5, "premium_pct": -0.06}  # 正式淨值回填
    assert s[1] == {"date": "2026-12-18", "nav": 90.19, "close": 90.0, "premium_pct": -0.21}   # 最新日用預估淨值
