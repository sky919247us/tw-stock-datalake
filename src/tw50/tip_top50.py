"""009816 追蹤之「臺灣指數公司特選臺灣TOP 50指數」季審預測。
規則：臺灣指數公司編製規則 V1.0.1（2026/03/30），重點：
- 母體：上市普通股，排除創新板、變更交易方法/停止買賣
- 流動性：12 個月成交金額前 20% 免檢、後 20% 刪除；其餘須近三月月均成交量 ≥ 10,000 張或月均週轉率 ≥ 6%
- 獲利：近四季稅後純益總和 > 0
- 自由流通量係數 < 10% 不納入
- 依「發行市值」排序取前 50，**沒有緩衝區**
- 審核基準日：2、5、8、11 月第 7 個交易日；資料截止：前一月最後交易日；基準日後間隔 5 個交易日生效

python -m tw50.tip_top50 --review 2026-11        # 回測
python -m tw50.tip_top50 --next                  # 下一次（用最新收盤，暫定）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests

from .calendar import is_trading_day, load_holidays, prev_trading_day
from .fetch import RAW, UA, fetch_company_basic, fetch_daily_close

ROOT = Path(__file__).resolve().parents[2]
REVIEW_MONTHS = (2, 5, 8, 11)


@dataclass(frozen=True)
class TipDates:
    cutoff: dt.date      # 資料截止（前一月最後交易日）
    base: dt.date        # 審核基準日（第 7 個交易日）
    effective: dt.date   # 生效（ETF 於當日收盤換股，次一交易日起生效）


def nth_trading_day(year: int, month: int, n: int, hol) -> dt.date:
    d, c = dt.date(year, month, 1), 0
    while True:
        if is_trading_day(d, hol):
            c += 1
            if c == n:
                return d
        d += dt.timedelta(days=1)


def add_trading_days(d: dt.date, k: int, hol) -> dt.date:
    while k:
        d += dt.timedelta(days=1)
        if is_trading_day(d, hol):
            k -= 1
    return d


def tip_review_dates(year: int, month: int, hol=None) -> TipDates:
    if month not in REVIEW_MONTHS:
        raise ValueError("審核月須為 2/5/8/11")
    hol = load_holidays() if hol is None else hol
    base = nth_trading_day(year, month, 7, hol)
    cutoff = prev_trading_day(dt.date(year, month, 1) - dt.timedelta(days=1), hol)
    return TipDates(cutoff, base, add_trading_days(base, 5, hol))


def next_review(today: dt.date, hol=None) -> tuple[str, TipDates]:
    hol = load_holidays() if hol is None else hol
    for y in (today.year, today.year + 1):
        for m in REVIEW_MONTHS:
            td = tip_review_dates(y, m, hol)
            if td.effective >= today:
                return f"{y}-{m:02d}", td
    raise RuntimeError


def fetch_pe(date: dt.date) -> pd.DataFrame:
    """BWIBBU_d：本益比為「-」代表近四季 EPS ≤ 0（作為「近四季稅後純益 > 0」的代理）。"""
    p = RAW / f"BWIBBU_{date:%Y%m%d}.json"
    if not p.exists():
        r = requests.get(f"https://www.twse.com.tw/exchangeReport/BWIBBU_d?response=json&date={date:%Y%m%d}&selectType=ALL",
                         headers=UA, timeout=30)
        r.raise_for_status()
        p.write_text(r.text, encoding="utf-8")
    d = json.loads(p.read_text(encoding="utf-8"))
    f = d["fields"]
    return pd.DataFrame({"code": [r[0].strip() for r in d["data"]],
                         "pe": [r[f.index("本益比")] for r in d["data"]],
                         "fin_q": [r[f.index("財報年/季")] for r in d["data"]]})


def build_tip_universe(cutoff: dt.date) -> pd.DataFrame:
    px = fetch_daily_close(cutoff)
    basic = fetch_company_basic()
    uni = px.merge(basic, on="code", how="inner")
    uni = uni[uni["close"].notna() & (uni["shares"] > 0)].copy()
    uni["innovation"] = uni["name"].str.endswith("-創")
    pe = fetch_pe(cutoff)
    uni = uni.merge(pe, on="code", how="left")
    uni["profitable"] = uni["pe"].fillna("-").str.replace(",", "").str.match(r"^\d")
    uni["mcap"] = uni["close"] * uni["shares"]
    return uni.sort_values("mcap", ascending=False).reset_index(drop=True)


def predict(cutoff: dt.date, members: set[str]) -> dict:
    uni = build_tip_universe(cutoff)
    reasons = {}
    for _, r in uni.head(120).iterrows():
        if r.innovation:
            reasons[r.code] = "創新板不納入"
        elif not r.profitable:
            reasons[r.code] = "近四季獲利 ≤ 0（本益比為「-」）"
    elig = uni[~uni.innovation & uni.profitable].reset_index(drop=True)
    elig["rank"] = range(1, len(elig) + 1)
    top = elig.head(50)
    new = set(top.code)
    adds = [c for c in top.code if c not in members]
    deletes = [c for c in members if c not in new]
    rank = dict(zip(elig.code, elig["rank"]))
    for c in adds:
        reasons[c] = f"合格股市值排名 {rank[c]}（前 50 即納入，無緩衝區）"
    for c in deletes:
        reasons.setdefault(c, f"合格股市值排名 {rank.get(c, '—')}，跌出前 50")
    return {"uni": uni, "elig": elig, "adds": adds, "deletes": deletes, "reasons": reasons}


def members_before(review: str) -> set[str]:
    """以 2026/10/31 持股（11 月審核前）為錨，依 announcements_009816.csv 前推/後推。"""
    cur = set(pd.read_csv(ROOT / "data" / "constituents" / "009816_2026-10-31.csv", dtype=str).code)
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    ann["ym"] = ann.review_date.str[:7]
    anchor = "2026-11"
    if review > anchor:  # 往後套用已公告的審核
        for ym in sorted(ann.ym.unique()):
            if anchor <= ym < review:
                a = ann[ann.ym == ym]
                cur = (cur - set(a[a.action == "delete"].code)) | set(a[a.action == "add"].code)
    else:  # 往前倒推
        for ym in sorted(ann.ym.unique(), reverse=True):
            if review <= ym < anchor:
                a = ann[ann.ym == ym]
                cur = (cur - set(a[a.action == "add"].code)) | set(a[a.action == "delete"].code)
    return cur


def event_study() -> pd.DataFrame:
    """009816 納入股：截止日收盤 / 基準日收盤 → 生效日收盤 的超額報酬（相對 0050，含息還原），
    以及生效日前後每日路徑（T = 生效日，ETF 於當日收盤換股）。"""
    from .event_study import window
    hol = load_holidays()
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    out = []
    for _, a in ann[ann.action == "add"].iterrows():
        y, m = int(a.review_date[:4]), int(a.review_date[5:7])
        td = tip_review_dates(y, m, hol)
        end = add_trading_days(td.effective, 10, hol)
        if end > dt.date.today():
            end = prev_trading_day(dt.date.today() - dt.timedelta(days=1), hol)
        s, b = window(a.code, td.cutoff, end), window("0050", td.cutoff, end)
        m_ = s.merge(b, on="date", suffixes=("", "_b")).set_index("date")
        if td.effective not in m_.index or td.cutoff not in m_.index:
            continue
        rel = lambda d0, d1: (m_.close[d1] / m_.close[d0]) - (m_.close_b[d1] / m_.close_b[d0])
        days = list(m_.index)
        ie = days.index(td.effective)
        path = {k - ie: rel(td.base, d) for k, d in enumerate(days) if d >= td.base}
        post = days[ie + 1:ie + 11]
        out.append({
            "review": a.review_date[:7], "code": a.code, "name": a["name"],
            "cutoff_to_eff": rel(td.cutoff, td.effective),
            "base_to_eff": rel(td.base, td.effective),
            "eff_to_post": rel(td.effective, post[-1]) if post else float("nan"),
            "post_days": len(post), "path": path,
        })
    return pd.DataFrame(out)


def export_tip(now: dt.datetime) -> dict:
    """網頁 / 通知用：下一次 009816 審核預測、回測命中、事件研究、時機參考。"""
    hol = load_holidays()
    today = now.date()
    review, td = next_review(today, hol)
    upto = today if now.hour >= 15 else today - dt.timedelta(days=1)
    data_date = prev_trading_day(min(td.cutoff, upto), hol)
    for _ in range(10):
        try:
            fetch_daily_close(data_date)
            break
        except Exception:
            data_date = prev_trading_day(data_date - dt.timedelta(days=1), hol)
    latest = ROOT / "data" / "constituents" / "009816_latest.csv"   # 每日自動更新的實際持股
    members = set(pd.read_csv(latest, dtype=str).code) if latest.exists() else members_before(review)
    res = predict(data_date, members)
    uni, elig = res["uni"], res["elig"]
    name = dict(zip(uni.code, uni.name))
    item = lambda c: {"code": c, "name": name.get(c, c), "reason": res["reasons"].get(c, "")}
    table = [{"rank": int(r["rank"]), "code": r.code, "name": r["name"], "mcap": round(r.mcap / 1e8),
              "member": r.code in members,
              "tag": "add" if r.code in res["adds"] else "delete" if r.code in res["deletes"] else ""}
             for _, r in elig[(elig["rank"] >= 40) & (elig["rank"] <= 62)].iterrows()]
    excluded = [{"code": r.code, "name": r["name"], "mcap": round(r.mcap / 1e8),
                 "reason": res["reasons"].get(r.code, "")} for _, r in uni.head(70).iterrows()
                if r.code in res["reasons"] and (r.innovation or not r.profitable)]

    # 回測（已公告的審核）
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    backtest = []
    for ym in sorted(ann.review_date.str[:7].unique()):
        y, m = map(int, ym.split("-"))
        t2 = tip_review_dates(y, m, hol)
        try:
            r2 = predict(t2.cutoff, members_before(ym))
        except Exception as e:  # 資料抓不到時略過
            backtest.append({"review": ym, "error": str(e)})
            continue
        o = ann[ann.review_date.str[:7] == ym]
        oa, od = set(o[o.action == "add"].code), set(o[o.action == "delete"].code)
        nm = dict(zip(r2["uni"].code, r2["uni"].name))
        backtest.append({"review": ym, "add_hit": len(oa & set(r2["adds"])), "add_n": len(oa),
                         "del_hit": len(od & set(r2["deletes"])), "del_n": len(od),
                         "miss": [nm.get(c, c) for c in sorted(oa - set(r2["adds"]))],
                         "wrong": [nm.get(c, c) for c in sorted(set(r2["adds"]) - oa)]})

    es = event_study()
    cols = ["cutoff_to_eff", "base_to_eff", "eff_to_post"]
    summ = {c: {"mean": float(es[c].mean()), "median": float(es[c].median()), "win": float((es[c] > 0).mean())} for c in cols}
    path = pd.DataFrame(list(es.path)).mean().sort_index()
    p = lambda v: f"{v * 100:+.1f}%"
    after_cut = add_trading_days(td.cutoff, 1, hol)
    timing = [
        {"phase": "截止日前", "start": prev_trading_day(td.cutoff - dt.timedelta(days=20), hol), "end": td.cutoff,
         "action": "watch", "label": "觀望（排名仍在變動）",
         "note": "009816 沒有緩衝區，月底收盤前排名每天都會變；第 45–55 名最容易進出。"},
        {"phase": "截止後首日 → 生效日前 2 日", "start": after_cut, "end": add_trading_days(td.base, 3, hol),  # = 生效日 T-2
         "action": "buy", "label": "買入參考區間",
         "note": f"截止日收盤即可依規則算出名單（回測命中率高）。截止日收盤→生效日平均 {p(summ['cutoff_to_eff']['mean'])}、中位數 {p(summ['cutoff_to_eff']['median'])}、勝率 {summ['cutoff_to_eff']['win']:.0%}（{len(es)} 檔，樣本少）。"},
        {"phase": "生效日前 1 日 → 生效日", "start": prev_trading_day(td.effective - dt.timedelta(days=1), hol), "end": td.effective,
         "action": "sell", "label": "賣出參考區間",
         "note": f"平均路徑（以基準日為起點）：T-1 {p(path.get(-1, 0))}、T {p(path.get(0, 0))}；ETF 在生效日收盤換股。"},
        {"phase": "生效後", "start": add_trading_days(td.effective, 1, hol), "end": None, "action": "avoid",
         "label": "不建議續抱（統計）",
         "note": f"生效後 10 日平均 {p(summ['eff_to_post']['mean'])}、中位數 {p(summ['eff_to_post']['median'])}、勝率 {summ['eff_to_post']['win']:.0%}。"},
    ]
    for t in timing:
        t["start"] = t["start"].isoformat()
        t["end"] = t["end"].isoformat() if t["end"] else None

    return {
        "review": review, "data_date": data_date.isoformat(), "final": data_date >= td.cutoff,
        "dates": {"cutoff": td.cutoff.isoformat(), "base": td.base.isoformat(), "effective": td.effective.isoformat()},
        "adds": [item(c) for c in res["adds"]], "deletes": [item(c) for c in res["deletes"]],
        "table": table, "excluded": excluded, "backtest": backtest, "timing": timing,
        "event": {"n": len(es), "summary": summ,
                  "path": [{"t": int(k), "v": float(v)} for k, v in path.items()],
                  "items": es.drop(columns="path").to_dict(orient="records")},
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", help="YYYY-MM，回測該次審核")
    ap.add_argument("--next", action="store_true")
    a = ap.parse_args(argv)
    hol = load_holidays()
    if a.next:
        review, td = next_review(dt.date.today(), hol)
    else:
        y, m = map(int, a.review.split("-"))
        review, td = a.review, tip_review_dates(y, m, hol)
    cutoff = min(td.cutoff, prev_trading_day(dt.date.today() - dt.timedelta(days=1), hol))
    res = predict(cutoff, members_before(review))
    name = dict(zip(res["uni"].code, res["uni"].name))
    f = lambda cs: "、".join(f"{name.get(c, c)}({c})" for c in cs) or "（無）"
    print(f"{review} 截止 {td.cutoff} 基準 {td.base} 生效 {td.effective}（使用 {cutoff} 收盤）")
    print("納入：", f(res["adds"]))
    print("刪除：", f(res["deletes"]))
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    o = ann[ann.review_date.str[:7] == review]
    if len(o):
        oa, od = set(o[o.action == "add"].code), set(o[o.action == "delete"].code)
        print(f"官方納入：{f(sorted(oa))}  命中 {len(oa & set(res['adds']))}/{len(oa)}")
        print(f"官方刪除：{f(sorted(od))}  命中 {len(od & set(res['deletes']))}/{len(od)}")
    for c in res["adds"] + res["deletes"]:
        print(" ", name.get(c, c), res["reasons"].get(c, ""))


if __name__ == "__main__":
    main()
