"""五年季審回測（2022–2026）：0050（FTSE 台灣50）與 009816（特選臺灣TOP50）。

站在「資料截止日前一個交易日」，只用當時可得資料預測納入／刪除。

歷史發行股數（point-in-time）：
  主法 = 母公司業主權益 ÷ 每股參考淨值（同一份 MOPS 報表）；備援 = 股本 ÷ 面額。
  MOPS 彙總報表 ajax_t163sb05（資產負債表，上市 sii）之「股本」（仟元），
  取「法定公告期限 < 預測日」的最新一季財報；股數 ≈ 股本×1000 / 面額。
  面額 = 最新股本×1000 / 最新 t187ap03_L 股數，若接近標準面額（10/5/1…）則取整；
  找不到則預設 10。此法會把特別股股本一併算入（以有效面額吸收，屬近似）。

python -m tw50.backtest5y
"""
from __future__ import annotations

import datetime as dt
import io
import json
import time
from pathlib import Path

import pandas as pd
import requests

from . import fetch
from .calendar import get_review_dates, load_holidays
from .constituents import members_before as members_0050, official as official_0050
from .rules import apply_rules, load_config
from .tip_top50 import fetch_pe, members_before as members_tip, tip_review_dates

ROOT = Path(__file__).resolve().parents[2]
RAW = fetch.RAW
MOPS_DIR = RAW / "mops_t163sb05"
UA = {"User-Agent": "Mozilla/5.0"}
STD_PAR = (10.0, 5.0, 1.0, 2.5, 0.5, 20.0, 100.0)
SLEEP = 2.5
# announcements.csv 未收錄、取自新聞的實際結果（自由時報 2026-12-04 報導，非官方原文，未逐字核對 FTSE 公告）
NEWS_0050 = {"2026Q4": ({"1301"}, {"2449"})}
LEAD = 1   # 預測日 = 截止日往前第 LEAD 個交易日（1 = 前一交易日；21 = 用 T-21 收盤預測、T-20 開盤可進場）
SUFFIX = ""


def pred_date(cutoff: dt.date) -> dt.date:
    d = cutoff
    for _ in range(LEAD):
        d = trading_on_or_before(d - dt.timedelta(days=1))
    return d

# ---------------------------------------------------------------- 價格（休市自動往前）

def _daily(d: dt.date) -> pd.DataFrame | None:
    """MI_INDEX；無資料（休市）回傳 None。快取壞檔（被擋的 HTML）會刪除重抓一次。"""
    p = RAW / f"MI_INDEX_{d:%Y%m%d}.json"
    for attempt in range(2):
        fresh = not p.exists()
        try:
            df = fetch.fetch_daily_close(d)
            if fresh:
                time.sleep(SLEEP)
            return df
        except ValueError as e:
            if fresh:
                time.sleep(SLEEP)
            if "無收盤資料" in str(e):
                return None
            p.unlink(missing_ok=True)  # JSON 解析失敗
            time.sleep(10)
    raise RuntimeError(f"MI_INDEX {d} 抓取失敗")


def trading_on_or_before(d: dt.date) -> dt.date:
    hol = load_holidays()
    for _ in range(15):
        if d.weekday() < 5 and d not in hol and _daily(d) is not None:
            return d
        d -= dt.timedelta(days=1)
    raise RuntimeError(f"{d} 前 15 日都無資料")


def _pe(d: dt.date) -> pd.DataFrame:
    p = RAW / f"BWIBBU_{d:%Y%m%d}.json"
    fresh = not p.exists()
    df = fetch_pe(d)
    if fresh:
        time.sleep(SLEEP)
    return df

# ---------------------------------------------------------------- MOPS 股本

def _mops_file(roc_year: int, season: int) -> Path:
    return MOPS_DIR / f"sii_{roc_year}_{season:02d}.html"


def fetch_capital(year: int, season: int) -> pd.DataFrame:
    """year 西元、season 1..4（4=年報）。回傳 code,capital_k（股本，仟元）。"""
    roc = year - 1911
    p = _mops_file(roc, season)
    if not p.exists():
        MOPS_DIR.mkdir(parents=True, exist_ok=True)
        data = {"encodeURIComponent": 1, "step": 1, "firstin": 1, "off": 1, "isQuery": "Y",
                "TYPEK": "sii", "year": roc, "season": f"{season:02d}"}
        last = None
        for attempt in range(2):
            try:
                r = requests.post("https://mopsov.twse.com.tw/mops/web/ajax_t163sb05", data=data,
                                  headers=UA, timeout=60)
                r.raise_for_status()
                if "股本" in r.text:
                    p.write_text(r.text, encoding="utf-8")
                    break
                last = "回應無股本欄位"
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(10)
        else:
            raise RuntimeError(f"MOPS {roc}Q{season} 失敗：{last}")
        time.sleep(SLEEP)
    tables = pd.read_html(io.StringIO(p.read_text(encoding="utf-8")))
    out = []
    for t in tables:
        cols = [str(c) for c in t.columns]
        if "股本" not in cols:
            continue
        code_col = [c for c in t.columns if str(c).replace(" ", "") == "公司代號"][0]
        eq_col = "歸屬於母公司業主之權益合計" if "歸屬於母公司業主之權益合計" in cols else "權益總額"
        out.append(pd.DataFrame({"code": t[code_col].astype(str).str.strip(),
                                 "capital_k": pd.to_numeric(t["股本"], errors="coerce"),
                                 "equity_k": pd.to_numeric(t.get(eq_col), errors="coerce") if eq_col in cols else float("nan"),
                                 "bvps": pd.to_numeric(t.get("每股參考淨值"), errors="coerce") if "每股參考淨值" in cols else float("nan")}))
    df = pd.concat(out).dropna(subset=["capital_k"])
    return df[df.capital_k > 0].drop_duplicates("code")


def report_deadline(year: int, season: int) -> dt.date:
    """一般公司法定公告期限（金融業 Q1/Q3 期限較晚，以前一季回補）。"""
    return {1: dt.date(year, 5, 15), 2: dt.date(year, 8, 14), 3: dt.date(year, 11, 14),
            4: dt.date(year + 1, 3, 31)}[season]


def available_reports(pred: dt.date, n: int = 3) -> list[tuple[int, int]]:
    """預測日當下已過公告期限的最新 n 份季報（新→舊）。"""
    out = []
    y, s = pred.year, 4
    while len(out) < n:
        if report_deadline(y, s) < pred:
            out.append((y, s))
        s -= 1
        if s == 0:
            y, s = y - 1, 4
    return out


_PAR: dict[str, float] | None = None


def par_values() -> dict[str, float]:
    global _PAR
    if _PAR is None:
        now = fetch.fetch_company_basic()
        cap = None
        for y, s in available_reports(dt.date.today(), 2):
            try:
                cap = fetch_capital(y, s)
                break
            except Exception:  # noqa: BLE001
                continue
        m = now.merge(cap, on="code")
        m = m[m.shares > 0]
        par = {}
        for c, k, sh in zip(m.code, m.capital_k, m.shares):
            eff = k * 1000 / sh
            snap = [p for p in STD_PAR if abs(eff / p - 1) < 0.05]
            par[c] = snap[0] if snap else (eff if 0.05 < eff < 200 else 10.0)
        _PAR = par
    return _PAR


def pit_shares(pred: dt.date) -> tuple[pd.DataFrame, str]:
    """預測日可得的股數。回傳 (code,shares,src_report)，與使用的主報表標籤。"""
    reps = available_reports(pred, 3)
    par = par_values()
    frames = []
    for y, s in reps:
        df = fetch_capital(y, s)
        df["src"] = f"{y}Q{s}"
        frames.append(df)
    df = pd.concat(frames).drop_duplicates("code", keep="first")  # 新報表優先，缺者以舊季補
    # 主法：母公司權益 ÷ 每股參考淨值（不受面額變更影響，如 材料*-KY、康霈* 的面額/分割）
    # 每股淨值 < 1 元或缺值時（四捨五入誤差大）才退回 股本 ÷ 面額
    by_par = df.capital_k * 1000 / df.code.map(par).fillna(10.0)
    by_bv = df.equity_k * 1000 / df.bvps
    ok = (df.bvps >= 1) & (df.equity_k > 0)
    df["shares"] = by_bv.where(ok, by_par)
    y, s = reps[0]
    return df[["code", "shares", "src"]], f"{y}Q{s}"

# ---------------------------------------------------------------- 母體

FILL_MIN_SHARES = 5e8      # 只回補大型股（停止交易的小型股不影響前 70 名）
FILL_LOOKBACK_DAYS = 30


def _fill_suspended(px: pd.DataFrame, sh: pd.DataFrame, pred: dt.date) -> pd.DataFrame:
    """預測日無收盤價（停止交易，如面額變更換發）的大型股，改用最近一個有成交的收盤價。"""
    has = set(px.loc[px.close.notna(), "code"])
    need = set(sh.loc[sh.shares >= FILL_MIN_SHARES, "code"]) - has
    if not need:
        return px
    px = px[~px.code.isin(need)].copy()
    px["filled_from"] = pd.NA
    hol = load_holidays()
    d, found = pred, []
    for _ in range(FILL_LOOKBACK_DAYS):
        d -= dt.timedelta(days=1)
        if d.weekday() >= 5 or d in hol:
            continue
        day = _daily(d)
        if day is None:
            continue
        hit = day[day.code.isin(need) & day.close.notna()].assign(filled_from=d.isoformat())
        if len(hit):
            found.append(hit)
            need -= set(hit.code)
        if not need:
            break
    return pd.concat([px, *found], ignore_index=True) if found else px


def _adjust_splits(sh: pd.DataFrame, px: pd.DataFrame, pred: dt.date) -> pd.DataFrame:
    """季報後才面額變更（如 康霈* 2025/7 面額 5→0.5）：季報股數是舊面額的，預測日股價卻已是新面額。
    條件：季報 股本÷現行面額 與 季報股數 差 f 倍（f≥2），且 預測日收盤 ÷ 季報期限日收盤 ≈ 1/f
    （落在 0.5/f～2/f），則股數 ×f。面額變更若在預測日之後，股價未跌，不調整。"""
    par = par_values()
    sh = sh.copy()
    sh["split_adj"] = 1.0
    cap = {}
    for y, s in {tuple(map(int, r.replace("Q", " ").split())) for r in sh.src}:
        c = fetch_capital(y, s)
        cap.update({(f"{y}Q{s}", k): v for k, v in zip(c.code, c.capital_k)})
    close = dict(zip(px.code, px.close))
    ref_px: dict[str, pd.DataFrame] = {}
    for i, r in sh.iterrows():
        p = par.get(r.code)
        k = cap.get((r.src, r.code))
        if not p or not k or not r.shares or r.code not in close or pd.isna(close[r.code]):
            continue
        f = k * 1000 / p / r.shares
        if f < 1.8 or not any(abs(f / (a / b) - 1) < 0.02 for a in STD_PAR for b in STD_PAR):
            continue  # 只認標準面額比（2、4、5、10、20…），排除增資／除權造成的非整數落差
        if r.src not in ref_px:
            y, s = map(int, r.src.replace("Q", " ").split())
            ref_px[r.src] = _daily(trading_on_or_before(report_deadline(y, s)))
        ref = ref_px[r.src]
        old = ref.loc[ref.code == r.code, "close"]
        if old.empty or pd.isna(old.iloc[0]) or old.iloc[0] <= 0:
            continue
        ratio = close[r.code] / old.iloc[0]
        if 0.5 / f <= ratio <= 2 / f:
            sh.at[i, "shares"] = r.shares * f
            sh.at[i, "split_adj"] = f
    return sh


def universe(pred: dt.date) -> tuple[pd.DataFrame, str]:
    px = _daily(pred)
    sh, rep = pit_shares(pred)
    px = _fill_suspended(px, sh, pred)
    sh = _adjust_splits(sh, px, pred)
    uni = px.merge(sh, on="code", how="inner")
    uni = uni[uni.close.notna() & (uni.shares > 0)].copy()
    uni["full_mcap"] = uni.close * uni.shares
    uni = uni.sort_values("full_mcap", ascending=False).reset_index(drop=True)
    uni["rank"] = range(1, len(uni) + 1)
    return uni, rep

# ---------------------------------------------------------------- 0050

def run_0050(quarters: list[tuple[int, int]]) -> list[dict]:
    cfg = load_config()
    rows = []
    for y, q in quarters:
        qs = f"{y}Q{q}"
        rd = get_review_dates(y, q)
        cutoff = trading_on_or_before(rd.cutoff)
        pred = pred_date(cutoff)
        uni, rep = universe(pred)
        members = members_0050(qs) if qs <= "2026Q3" else members_0050("2026Q4")
        res = apply_rules(uni, members, cfg)
        excl = {c for c, w in res.reasons.items() if w.startswith(("人工排除", "流通率"))}
        elig = uni[~uni.code.isin(excl)].reset_index(drop=True)
        elig["rank"] = range(1, len(elig) + 1)
        if qs <= "2026Q3":
            oa, od = official_0050(qs)
            has_actual = True
        elif qs in NEWS_0050:
            oa, od = NEWS_0050[qs]
            has_actual = True
        else:
            oa, od, has_actual = set(), set(), False
        rows.append(dict(etf="0050", review=qs, cutoff=cutoff, pred_date=pred, report=rep,
                         members=members, elig=elig, uni=uni, adds=res.adds, deletes=res.deletes,
                         reserve=res.reserve, act_add=oa, act_del=od, has_actual=has_actual))
        print(qs, pred, "pred +", res.adds, "-", res.deletes, "| act +", sorted(oa), "-", sorted(od), flush=True)
    return rows

# ---------------------------------------------------------------- 009816

def tip_top(pred: dt.date) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    uni, rep = universe(pred)
    uni["innovation"] = uni.name.str.endswith("-創")
    pe = _pe(pred)
    uni = uni.merge(pe, on="code", how="left")
    uni["profitable"] = uni.pe.fillna("-").astype(str).str.replace(",", "").str.match(r"^\d")
    elig = uni[~uni.innovation & uni.profitable].reset_index(drop=True)
    elig["rank"] = range(1, len(elig) + 1)
    return uni, elig, rep


def run_009816(reviews: list[tuple[int, int]]) -> list[dict]:
    """reviews 由舊到新；第一筆僅作模擬起始集合。2026 起使用實際成分股與實際公告。"""
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    ann["ym"] = ann.review_date.str[:7]
    rows, sim = [], None
    for y, m in reviews:
        ym = f"{y}-{m:02d}"
        td = tip_review_dates(y, m)
        cutoff = trading_on_or_before(td.cutoff)
        pred = pred_date(cutoff)
        uni, elig, rep = tip_top(pred)
        top = list(elig.code.head(50))
        real = y >= 2026
        if real:
            members = members_tip(ym)
        else:
            members = sim
        sim = set(top)
        if members is None:
            print(ym, "模擬起始集合", flush=True)
            continue
        adds = [c for c in top if c not in members]
        rank = dict(zip(elig.code, elig["rank"]))
        deletes = sorted((c for c in members if c not in sim), key=lambda c: rank.get(c, 9999))
        o = ann[ann.ym == ym]
        oa, od = set(o[o.action == "add"].code), set(o[o.action == "delete"].code)
        rows.append(dict(etf="009816", review=ym, cutoff=cutoff, pred_date=pred, report=rep,
                         members=members, elig=elig, uni=uni, adds=adds, deletes=deletes, reserve=[],
                         act_add=oa, act_del=od, has_actual=real))
        print(ym, pred, "pred +", adds, "-", deletes, "| act +", sorted(oa), "-", sorted(od), flush=True)
    return rows

# ---------------------------------------------------------------- 輸出

def _info(r: dict, c: str) -> tuple[str, str, float]:
    e, u = r["elig"], r["uni"]
    row = e[e.code == c]
    rk = int(row["rank"].iloc[0]) if len(row) else None
    row2 = u[u.code == c]
    name = row2.name.iloc[0] if len(row2) else c
    mc = float(row2.full_mcap.iloc[0]) / 1e8 if len(row2) else float("nan")
    return name, (str(rk) if rk else "不合格/無資料"), mc


def to_frame(rows: list[dict]) -> pd.DataFrame:
    recs = []
    for r in rows:
        for action, pr, ac in (("add", r["adds"], r["act_add"]), ("delete", r["deletes"], r["act_del"])):
            for c in list(dict.fromkeys(list(pr) + sorted(ac - set(pr)))):
                name, rk, mc = _info(r, c)
                recs.append(dict(etf=r["etf"], review=r["review"], pred_date=r["pred_date"].isoformat(),
                                 shares_report=r["report"], action=action, code=c, name=name, rank=rk,
                                 mcap_e8=round(mc, 1) if mc == mc else "", predicted=int(c in pr),
                                 actual=int(c in ac) if r["has_actual"] else "",
                                 has_actual=int(r["has_actual"])))
    return pd.DataFrame(recs)


def _fmt(r, codes):
    if not codes:
        return "（無）"
    out = []
    for c in codes:
        n, rk, mc = _info(r, c)
        out.append(f"{n}({c}) #{rk} {mc:,.0f}億" if mc == mc else f"{n}({c}) #{rk}")
    return "、".join(out)


def summarize(rows: list[dict]) -> dict:
    s = dict(n=0, a_hit=0, a_act=0, a_pred=0, d_hit=0, d_act=0, d_pred=0, exact=0)
    for r in rows:
        if not r["has_actual"]:
            continue
        pa, pd_ = set(r["adds"]), set(r["deletes"])
        s["n"] += 1
        s["a_hit"] += len(pa & r["act_add"]); s["a_act"] += len(r["act_add"]); s["a_pred"] += len(pa)
        s["d_hit"] += len(pd_ & r["act_del"]); s["d_act"] += len(r["act_del"]); s["d_pred"] += len(pd_)
        s["exact"] += int(pa == r["act_add"] and pd_ == r["act_del"])
    return s


def _pct(a, b):
    return f"{a}/{b} = {a / b:.0%}" if b else f"{a}/0"


def write_report(r50: list[dict], rtip: list[dict], notes: list[str]) -> Path:
    L = ["# 0050 / 009816 五年季審回測（2022–2026）", "",
         f"- 產生時間：{dt.datetime.now():%Y-%m-%d %H:%M}（python -m tw50.backtest5y）",
         ("- 預測日 = 資料截止日的前一個交易日；" if LEAD == 1 else f"- 預測日 = 資料截止日往前第 {LEAD} 個交易日（約一個月前；用該日收盤預測，次一交易日開盤＝T-{LEAD-1} 可進場）；") + "只用當日收盤 + 當時已過公告期限的最新季報股本。",
         "- 市值 = 收盤 × 推估發行股數（MOPS 資產負債表：母公司權益 ÷ 每股參考淨值；淨值<1 元才用 股本÷面額），**不含流通率、流動性**；非投資建議。", ""]
    L += notes + [""]
    L += ["## 命中率總表", "",
          "| ETF | 季數 | 納入命中/實際 (召回) | 納入命中/預測 (精確) | 刪除命中/實際 (召回) | 刪除命中/預測 (精確) | 完全命中季數 |",
          "|---|---:|---|---|---|---|---:|"]
    for lab, rows in (("0050（2022Q1–2026Q4 實際）", r50), ("009816（2026 實際 4 次）", [r for r in rtip if r["has_actual"]])):
        s = summarize(rows)
        L.append(f"| {lab} | {s['n']} | {_pct(s['a_hit'], s['a_act'])} | {_pct(s['a_hit'], s['a_pred'])} | "
                 f"{_pct(s['d_hit'], s['d_act'])} | {_pct(s['d_hit'], s['d_pred'])} | {s['exact']} |")
    L.append("")
    for title, rows in (("0050（FTSE TWSE 台灣50）", r50), ("009816（特選臺灣TOP50）", rtip)):
        L += [f"## {title}", ""]
        for r in rows:
            L += [f"### {r['review']}" + ("" if r["has_actual"] else "（無實際資料可比對）"), "",
                  f"- 截止日 {r['cutoff']}；預測日 {r['pred_date']}；股本來源 {r['report']}（缺者以前兩季補）",
                  f"- 預測納入：{_fmt(r, r['adds'])}",
                  f"- 預測刪除：{_fmt(r, r['deletes'])}"]
            if r.get("reserve"):
                L.append(f"- 候補：{_fmt(r, r['reserve'])}")
            if r["has_actual"]:
                pa, pd_ = set(r["adds"]), set(r["deletes"])
                L += [f"- 實際納入：{_fmt(r, sorted(r['act_add']))}",
                      f"- 實際刪除：{_fmt(r, sorted(r['act_del']))}",
                      f"- 納入 命中 {_fmt(r, sorted(pa & r['act_add']))}｜漏抓 {_fmt(r, sorted(r['act_add'] - pa))}｜誤報 {_fmt(r, sorted(pa - r['act_add']))}",
                      f"- 刪除 命中 {_fmt(r, sorted(pd_ & r['act_del']))}｜漏抓 {_fmt(r, sorted(r['act_del'] - pd_))}｜誤報 {_fmt(r, sorted(pd_ - r['act_del']))}"]
            L.append("")
    out = ROOT / "reports" / f"backtest_5y{SUFFIX}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def main(argv=None):
    import argparse
    global LEAD, SUFFIX
    ap = argparse.ArgumentParser()
    ap.add_argument("--lead", type=int, default=1, help="預測日 = 截止日前第 N 個交易日（預設 1）")
    a = ap.parse_args(argv)
    LEAD = a.lead
    SUFFIX = "" if LEAD == 1 else f"_lead{LEAD}"
    q50 = [(y, q) for y in range(2022, 2027) for q in (1, 2, 3, 4)]
    qtip = [(2021, 11)] + [(y, m) for y in range(2022, 2027) for m in (2, 5, 8, 11)]
    r50 = run_0050(q50)
    rtip = run_009816(qtip)
    notes = ["### 說明與資料缺口", "",
             "- 0050 實際結果取自 data/announcements.csv；2023Q4 該檔無紀錄，維基變動表亦無 2023 年 12 月列，視為「無變動」季（未確認）。",
             "- 0050 2026Q4 實際結果取自新聞（自由時報 2026-12-04：納入台塑 1301、刪除京元電子 2449，12/18 收盤後生效），未以 FTSE/證交所原始公告核對（未確認）。",
             "- 009816 2022–2025 為假設性模擬（指數當時尚未存在）：無緩衝區，成分股 = 上一次模擬的前 50；**無實際資料可比對**，不計入命中率。",
             "- 009816 流動性篩選（成交金額／週轉率）與自由流通係數 <10% 規則未實作；獲利以 BWIBBU 本益比「-」代理近四季虧損。",
             "- 0050 未用流通率資料（data/freefloat.csv 不存在 → 一律視為通過），manual_exclude 照 config.yaml。"]
    df = to_frame(r50)
    df.to_csv(ROOT / "reports" / f"backtest_5y{SUFFIX}_0050.csv", index=False, encoding="utf-8-sig")
    to_frame(rtip).to_csv(ROOT / "reports" / f"backtest_5y{SUFFIX}_009816.csv", index=False, encoding="utf-8-sig")
    out = write_report(r50, rtip, notes)
    print("報表：", out)


if __name__ == "__main__":
    main()
