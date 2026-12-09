"""納入股進場/出場時點研究（開盤價）。python -m tw50.entry_timing
0050：2022Q1–2026Q4 實際納入股；009816：2026-02/05/08/11。
價格：TWSE STOCK_DAY 開盤價；含息還原（TWT49U）另算，矩陣用還原後報酬。
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from .calendar import get_review_dates, load_holidays, nth_friday
from .event_study import exdiv_month, stock_month
from .tip_top50 import tip_review_dates

ROOT = Path(__file__).resolve().parents[2]
FEE, TAX = 0.001425, 0.003
PTS = ["T-20", "cutoff", "announce", "ann+1", "execution", "effective", "eff+5", "eff+10", "eff+20"]

# 實際公告日覆核（網路查證）；未列者沿用規則並標「規則」
ANNOUNCE_OVERRIDE: dict[str, tuple[dt.date, str]] = {}
# 2026Q4 實際新增依新聞（未確認官方）
EXTRA_ADDS = [("2026Q4", "1301", "台塑")]


def months_between(a: dt.date, b: dt.date):
    d = a.replace(day=1)
    while d <= b:
        yield d.year, d.month
        d = (d + dt.timedelta(days=32)).replace(day=1)


_cal: dict = {}


def trading_days(a: dt.date, b: dt.date) -> list[dt.date]:
    out = []
    for y, m in months_between(a, b):
        if (y, m) not in _cal:
            df = stock_month("0050", y, m)
            _cal[(y, m)] = sorted(df.date) if len(df) else []
        out += _cal[(y, m)]
    return [d for d in out if a <= d <= b]


def snap(d: dt.date, cal: list[dt.date], fwd: bool):
    if not cal or d > cal[-1]:
        return None, False  # 尚未發生（未來日期）
    if d in cal:
        return d, False
    if fwd:
        c = [x for x in cal if x > d]
        return (c[0] if c else None), True
    c = [x for x in cal if x < d]
    return (c[-1] if c else None), True


_px: dict = {}


SPLIT_RATIOS = (2, 2.5, 4, 5, 10, 20)


def _split_factors(df: pd.DataFrame) -> pd.Series:
    """面額變更／分割還原（如 0050 2025-06-18 一拆四）。台股漲跌幅 ±10%，
    開盤價 < 前收 0.55 倍且比值接近標準分割倍數（誤差 15%）即視為分割，當日因子 = 倍數。"""
    prev = df.close.shift(1)
    r = prev / df.open
    out = pd.Series(1.0, index=df.index)
    for i, v in r.items():
        if pd.notna(v) and v > 1.8:
            k = min(SPLIT_RATIOS, key=lambda x: abs(v / x - 1))
            if abs(v / k - 1) < 0.15:
                out[i] = float(k)
    return out


def prices(code: str, a: dt.date, b: dt.date) -> pd.DataFrame:
    frames = []
    for y, m in months_between(a, b):
        if (y, m) > (dt.date.today().year, dt.date.today().month):
            continue
        k = (code, y, m)
        if k not in _px:
            try:
                _px[k] = stock_month(code, y, m)
            except Exception:
                _px[k] = pd.DataFrame()
        frames.append(_px[k])
    df = pd.concat(frames) if frames else pd.DataFrame()
    if df.empty:
        return pd.DataFrame(columns=["date", "open", "close", "adj"])
    df = df[(df.date >= a) & (df.date <= b)].sort_values("date").reset_index(drop=True)
    ex = {}
    for y, m in months_between(a, b):
        if (y, m) <= (dt.date.today().year, dt.date.today().month):
            try:
                ex.update(exdiv_month(y, m))
            except Exception:
                pass
    f = df.date.map(lambda x: ex.get((code, x), 1.0))
    f = f * _split_factors(df)
    df["adj"] = f.cumprod()
    df["exdiv"] = f != 1.0
    return df


def event_points(rule: dict, cal: list[dt.date]):
    pts, notes = {}, []
    for k in ("cutoff", "announce", "execution"):
        d, moved = snap(rule[k], cal, False)
        pts[k] = d
        if moved:
            notes.append(f"{k} {rule[k]}→{d}")
    d, moved = snap(rule["effective"], cal, True)
    pts["effective"] = d
    if moved:
        notes.append(f"effective {rule['effective']}→{d}")
    a = [x for x in cal if x > pts["announce"]]
    pts["ann+1"] = a[0] if (a and pts["announce"]) else None
    i = cal.index(pts["cutoff"])
    pts["T-20"] = cal[i - 20] if i >= 20 else None
    if pts["effective"] is not None and pts["effective"] in cal:
        j = cal.index(pts["effective"])
        for k in (5, 10, 20):
            pts[f"eff+{k}"] = cal[j + k] if j + k < len(cal) else None
    else:
        for k in (5, 10, 20):
            pts[f"eff+{k}"] = None
    return pts, notes


def build_rows(index: str, quarter: str, code: str, name: str, rule: dict, src: str):
    lo = rule["cutoff"] - dt.timedelta(days=50)
    hi = rule["effective"] + dt.timedelta(days=45)
    cal = trading_days(lo, hi)
    pts, notes = event_points(rule, cal)
    s, b = prices(code, lo, hi), prices("0050", lo, hi)
    row = {"index": index, "quarter": quarter, "code": code, "name": name, "announce_src": src,
           "date_notes": "; ".join(notes)}
    for p in PTS:
        d = pts.get(p)
        row[f"{p}_date"] = d
        for tag, df in (("", s), ("bm_", b)):
            r = df[df.date == d] if d is not None else df.iloc[0:0]
            row[f"{tag}{p}_open"] = float(r.open.iloc[0]) if len(r) else np.nan
            row[f"{tag}{p}_close"] = float(r.close.iloc[0]) if len(r) else np.nan
            row[f"{tag}{p}_adj"] = float(r.adj.iloc[0]) if len(r) else np.nan
    # 除權息落在 T-20 ~ eff+20 之間
    dmin = pts.get("T-20") or pts["cutoff"]
    dmax = next((pts[p] for p in reversed(PTS) if pts.get(p)), pts["cutoff"])
    exs = s[(s.date > dmin) & (s.date <= dmax) & s.exdiv].date.tolist() if len(s) else []
    row["exdiv_in_window"] = ",".join(str(x) for x in exs)
    return row


def ret(row, a, b, tag="", adj=True, sell_field="open"):
    pa, pb = row[f"{tag}{a}_open"], row[f"{tag}{b}_{sell_field}"]
    if adj:
        pa, pb = pa * row[f"{tag}{a}_adj"], pb * row[f"{tag}{b}_adj"]
    return pb / pa - 1


def net(r):
    return (1 + r) * (1 - FEE - TAX) / (1 + FEE) - 1


def collect_0050():
    hol = load_holidays()
    ann = pd.read_csv(ROOT / "data" / "announcements.csv", dtype=str)
    adds = ann[(ann.action == "add") & (ann.quarter >= "2022Q1") & (ann.quarter <= "2026Q4")]
    lst = [(r.quarter, r.code, r.name) for r in adds.itertuples()]
    lst += [x for x in EXTRA_ADDS if x[0] not in set(adds.quarter)]
    rows, dates = [], []
    for y in range(2022, 2027):
        for q in range(1, 5):
            rd = get_review_dates(y, q, hol)
            # 實證：富時於審核月第 1 個週五盤後公告（2022-03-04、2023-06-02、2024-09-06、2025-09-05、2026-12-04 新聞查證）
            rule = dict(cutoff=rd.cutoff, announce=nth_friday(y, q * 3, 1), execution=rd.execution, effective=rd.effective)
            qs = f"{y}Q{q}"
            src = "第1個週五盤後（5季新聞查證，其餘依此規律推定）"
            if qs in ANNOUNCE_OVERRIDE:
                rule["announce"], src = ANNOUNCE_OVERRIDE[qs]
            dates.append({"quarter": qs, **{k: v for k, v in rule.items()}, "announce_src": src})
            for qq, code, name in lst:
                if qq == qs:
                    rows.append(build_rows("0050", qs, code, name, rule, src))
    return pd.DataFrame(rows), pd.DataFrame(dates)


def collect_009816():
    hol = load_holidays()
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    rows, dates = [], []
    for m in (2, 5, 8, 11):
        td = tip_review_dates(2026, m, hol)
        sub = ann[(ann.action == "add") & (ann.review_date.str[5:7] == f"{m:02d}")]
        csv_d = dt.date.fromisoformat(sub.review_date.iloc[0]) if len(sub) else None
        # 映射：cutoff=資料截止；announce=CSV review_date（推定公告日，未確認）；execution=生效前一交易日（ETF 當日收盤換股）；effective=次一交易日
        cal = trading_days(td.cutoff - dt.timedelta(days=50), td.effective + dt.timedelta(days=45))
        eff_exec = td.effective  # 規則：基準日後 5 交易日當日收盤換股
        nxt = [d for d in cal if d > eff_exec]
        rule = dict(cutoff=td.cutoff, announce=td.base, execution=csv_d or eff_exec,
                    effective=nxt[0] if nxt else eff_exec + dt.timedelta(days=1))
        dates.append({"quarter": f"2026-{m:02d}", "base": td.base, **rule,
                      "announce_src": "announce 欄=審核基準日（公告日未找到公開資料，未確認）；execution=CSV review_date=規則換股日"})
        for r in sub.itertuples():
            rows.append(build_rows("009816", f"2026-{m:02d}", r.code, r.name, rule, "CSV"))
    return pd.DataFrame(rows), pd.DataFrame(dates)


def matrix(df: pd.DataFrame):
    out = []
    for i, a in enumerate(PTS):
        for b in PTS[i + 1:]:
            r = df.apply(lambda x: ret(x, a, b), axis=1)
            bm = df.apply(lambda x: ret(x, a, b, "bm_"), axis=1)
            ex = (r - bm).dropna()
            nx = (r.map(net) - bm).dropna()
            out.append({"buy": a, "sell": b, "n": len(ex), "mean_ex": ex.mean(), "median_ex": ex.median(),
                        "win": (ex > 0).mean() if len(ex) else np.nan, "mean_net_ex": nx.mean(),
                        "win_net": (nx > 0).mean() if len(nx) else np.nan, "mean_raw": r.dropna().mean()})
    return pd.DataFrame(out)


def md_table(df: pd.DataFrame) -> str:
    h = "| " + " | ".join(df.columns) + " |" + chr(10) + "|" + "---|" * len(df.columns) + chr(10)
    return h + chr(10).join("| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False))


def pct(x):
    return "" if pd.isna(x) else f"{x*100:+.2f}%"


def grid(m: pd.DataFrame, col: str, fmt) -> str:
    hdr = "| 買＼賣 | " + " | ".join(PTS[1:]) + " |\n|" + "---|" * len(PTS) + "\n"
    lines = []
    for a in PTS[:-1]:
        cells = []
        for b in PTS[1:]:
            r = m[(m.buy == a) & (m.sell == b)]
            cells.append(fmt(r[col].iloc[0]) if len(r) else "—")
        lines.append(f"| {a} | " + " | ".join(cells) + " |")
    return hdr + "\n".join(lines)


def event_table(df: pd.DataFrame) -> str:
    seq = ["cutoff", "announce", "execution", "effective"]
    h = ("| 季 | 代號 | 名稱 | 基準日 | 公告日 | 執行日 | 生效日 | 開盤(基/公/執/生) | 基→公 | 公→執 | 執→生 | 基→生 | 基→生超額 | 除息 |\n"
         "|" + "---|" * 14 + "\n")
    lines = []
    for _, x in df.iterrows():
        ds = " | ".join(str(x[f"{p}_date"] or "") for p in seq)
        op = "/".join("" if pd.isna(x[f"{p}_open"]) else f"{x[f'{p}_open']:g}" for p in seq)
        rs = [pct(ret(x, seq[i], seq[i + 1])) for i in range(3)]
        tot, ex = ret(x, "cutoff", "effective"), ret(x, "cutoff", "effective") - ret(x, "cutoff", "effective", "bm_")
        lines.append(f"| {x.quarter} | {x.code} | {x['name']} | {ds} | {op} | " + " | ".join(rs)
                     + f" | {pct(tot)} | {pct(ex)} | {x.exdiv_in_window or ''} |")
    return h + "\n".join(lines)


def ext_table(df: pd.DataFrame) -> str:
    h = "| 季 | 代號 | T-20 開 | eff+5 開/收 | eff+10 開/收 | eff+20 開/收 | T-20→基準 超額 | 生效→eff+20 超額 |\n|" + "---|" * 8 + "\n"
    L = []
    for _, x in df.iterrows():
        f = lambda p: "" if pd.isna(x[f"{p}_open"]) else f"{x[f'{p}_open']:g}/{x[f'{p}_close']:g}"
        a = ret(x, "T-20", "cutoff") - ret(x, "T-20", "cutoff", "bm_")
        b = ret(x, "effective", "eff+20") - ret(x, "effective", "eff+20", "bm_")
        t20 = "" if pd.isna(x["T-20_open"]) else f"{x['T-20_open']:g}"
        L.append(f"| {x.quarter} | {x.code} | {t20} | {f('eff+5')} | {f('eff+10')} | {f('eff+20')} | {pct(a)} | {pct(b)} |")
    return h + "\n".join(L)


NOTES = """## 日期查證
- 公告日：規則原為「第 1 個週五前一交易日」，但新聞查證 2022-03-04、2023-06-02、2024-09-06、2025-09-05、2026-12-04 皆為**審核月第 1 個週五盤後**公布（工商時報、自由財經、經濟日報、口袋學堂等），故全期改用第 1 個週五；其餘 15 季依此規律推定（未逐季查證）。因盤後公布，第一個能據以交易的開盤為 `ann+1`（次一交易日）。
- 2022Q2：第 1 個週五 2022-06-03 為端午休市，改取前一交易日 06-02（實際公告日未確認）。
- 審核資料基準日：2022Q1=2/21、2023Q2=5/22 與新聞一致；其餘依規則。
- 所有日期皆以 0050 實際有交易的日子校正；2026Q4（台塑 1301，已由 2026-12 新聞確認）執行日 12/18、生效日 12/21 尚未到，相關欄位空白。
- 009816：announce 欄放「審核基準日」（第 7 個交易日）；未找到臺灣指數公司公開的公告日，未確認。execution = CSV review_date（與規則換股日一致），effective = 次一交易日。

## 方法
- 全用開盤價；報酬以 TWT49U 除權息還原（個股與 0050 同步），`exdiv_in_window` 欄列出窗口內個股除權息日。
- 超額 = 個股報酬 − 0050 報酬（同日開盤進出）。淨額：個股買 0.1425%、賣 0.1425% + 證交稅 0.3%；0050 基準不扣費。
- 0050 預測器（reports/backtest_5y.md）新增命中率約 97%，所以「基準日就依預測買進」在操作上可行；但 T-20 進場需更早的預測，命中率未驗證。

## 結論（歷史統計，非投資建議；n≈32–33）
1. **超額報酬主要發生在基準日之前**：T-20→基準日 平均超額 +11.2%、中位 +11.7%、勝率 82%（淨 +10.5%）。等到基準日才買，多數行情已過。
2. **基準日→公告日 為負**：平均 −2.4%、勝率 39%；基準日買進持有到生效日幾乎持平（+0.3%，勝率 44%）。
3. **公告後到執行日仍有一段**：ann+1 開盤→執行日開盤 平均 +6.5%（中位 +1.5%，勝率 53%）；公告當天(週五)開盤→執行日 +5.4%（中位 +2.3%，勝率 63%）。平均被少數大漲股拉高，中位數只有 1–2%。
4. **執行日起明顯反轉**：執行日→eff+5 平均 −4.0%、勝率僅 16%；生效日→eff+5 −2.2%、勝率 22%。持有到 eff+20 仍為負（中位 −3.7%）。
5. 數據支持的時點：進場最好在基準日前（約 T-20）；若只能依公告/預測進場，較佳出場點是**執行日開盤（不晚於執行日）**，避免持有跨過生效日。
6. 注意：樣本小、平均受極端值（如 2025Q2 臺光電 ann+1→執行日超額 +82%、2026Q1 欣興 +44%、金像電 +36%）影響大，中位數遠低於平均；未計滑價；7–9 月窗口有除息（已還原）；不同年度市場環境差異大。
"""


def main():
    d50, dt50 = collect_0050()
    d98, dt98 = collect_009816()
    allev = pd.concat([d50, d98], ignore_index=True)
    allev.to_csv(ROOT / "reports" / "entry_timing_events.csv", index=False, encoding="utf-8-sig")
    m50, m98 = matrix(d50), matrix(d98)
    md = ["# 納入股進出場時點研究（開盤價）", "",
          f"產生：{dt.date.today()}。歷史統計，非投資建議。", "",
          NOTES, "## 0050 審核日程（規則推算 + 以 0050 實際交易日校正）", "",
          md_table(dt50), "",
          "## 0050 各事件（原始開盤價；報酬為含息還原）", "", event_table(d50), "",
          "### 延伸點位", "", ext_table(d50), "",
          f"## 0050 矩陣（n 最多 {len(d50)}；超額 = 個股 − 0050，同為開盤進出、含息還原）", "",
          "### 平均超額報酬（毛）", "", grid(m50, "mean_ex", pct), "",
          "### 中位數超額報酬（毛）", "", grid(m50, "median_ex", pct), "",
          "### 勝率（超額>0）", "", grid(m50, "win", lambda v: "" if pd.isna(v) else f"{v*100:.0f}%"), "",
          "### 平均超額報酬（扣手續費 0.1425%×2 + 證交稅 0.3%；0050 不扣）", "", grid(m50, "mean_net_ex", pct), "",
          "### 淨勝率", "", grid(m50, "win_net", lambda v: "" if pd.isna(v) else f"{v*100:.0f}%"), "",
          "### 樣本數", "", grid(m50, "n", lambda v: f"{int(v)}"), "",
          "## 009816（特選臺灣TOP50）", "", md_table(dt98), "",
          event_table(d98), "", ext_table(d98), "",
          "### 009816 平均超額 / 勝率", "", grid(m98, "mean_ex", pct), "",
          grid(m98, "win", lambda v: "" if pd.isna(v) else f"{v*100:.0f}%"), ""]
    (ROOT / "reports" / "entry_timing.md").write_text("\n".join(md), encoding="utf-8")
    print(m50.sort_values("mean_ex", ascending=False).head(15).to_string())
    print(m98.to_string())


if __name__ == "__main__":
    main()
