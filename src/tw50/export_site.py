"""產生網頁用的 JSON：python -m tw50.export_site [--cutoff YYYY-MM-DD]"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import pandas as pd

from .calendar import get_review_dates, load_holidays, prev_trading_day
from .constituents import ANCHOR
from .rank import build_universe
from .rules import apply_rules, load_config

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "data"
TZ = dt.timezone(dt.timedelta(hours=8))

LEAD_009816 = {  # 009816 新納入（手動維護）
    "2026-11-17": ["1301", "1326", "3189"],
}
PREV_RESERVE = {"2026Q4": ["1301", "3481", "3189", "2379", "2615"]}  # 上季公告候補


def today_tw() -> dt.date:
    return dt.datetime.now(TZ).date()


def current_review(today: dt.date):
    """回傳 (quarter 字串, ReviewDates)：執行日尚未過的最近一季。"""
    for y in (today.year, today.year + 1):
        for q in (1, 2, 3, 4):
            rd = get_review_dates(y, q)
            if rd.execution >= today:
                return f"{y}Q{q}", rd
    raise RuntimeError("找不到下一季審核")


def latest_close_date(upto: dt.date, hol) -> dt.date:
    """upto 當天或之前、TWSE 有資料的最近交易日（最多往回 10 天）。"""
    d = prev_trading_day(upto, hol)
    for _ in range(10):
        try:
            build_universe(d)
            return d
        except Exception:
            d = prev_trading_day(d - dt.timedelta(days=1), hol)
    raise RuntimeError("找不到可用收盤資料")


def trading_days_before(d: dt.date, k: int, hol) -> dt.date:
    for _ in range(k):
        d = prev_trading_day(d - dt.timedelta(days=1), hol)
    return d


def build_timing(rd, hol, event: dict, today: dt.date) -> list[dict]:
    """依歷史統計標出本季各階段的買入／賣出參考區間（非投資建議）。"""
    from .calendar import next_trading_day
    post = event["summary"]["post2020"]
    path = {x["t"]: x["v"] for x in event["avg_path"]}
    peak_t = max(path, key=path.get)
    t2 = trading_days_before(rd.execution, 2, hol)
    t1 = trading_days_before(rd.execution, 1, hol)
    first_after = next_trading_day(rd.announce + dt.timedelta(days=1), hol)
    p = lambda v: f"{v * 100:+.1f}%"
    w = [
        {"phase": "截止 → 公告", "start": next_trading_day(rd.cutoff + dt.timedelta(days=1), hol), "end": rd.announce,
         "action": "watch", "label": "觀望（押寶期）",
         "note": "名單未公告，押錯風險最高；FinLab 統計 2020 年後此段納入股平均 −0.5%、勝率約 50%。"},
        {"phase": "公告後首日 → 執行日前", "start": first_after, "end": trading_days_before(rd.execution, 3, hol),
         "action": "buy", "label": "買入參考區間",
         "note": f"名單已確定。2020 年後次日開盤買進持有到執行日平均 {p(post['from_next_open'])}；公告後首日平均跳空 {p(post['gap'])}（多半沒有跳空到買不到）。"},
        {"phase": "執行日前 2 日 → 執行日", "start": t2, "end": rd.execution,
         "action": "sell", "label": "賣出參考區間",
         "note": f"平均超額路徑：T-2 {p(path.get(-2, 0))}、T-1 {p(path.get(-1, 0))}、T {p(path.get(0, 0))}；歷史高點最常落在 T-1～T（全樣本平均最高在 {'T（執行日）' if peak_t == 0 else f'T{peak_t}'}）。被動資金在執行日尾盤集合競價買進。"},
        {"phase": "生效後", "start": rd.effective, "end": None,
         "action": "avoid", "label": "不建議續抱（統計）",
         "note": "FinLab 統計納入股生效後 20 日平均 −1.8%、勝率約 38%。"},
    ]
    for x in w:
        x["start"] = x["start"].isoformat()
        x["end"] = x["end"].isoformat() if x["end"] else None
        x["active"] = x["start"] <= today.isoformat() <= (x["end"] or "9999")
    return w


def export(cutoff: dt.date | None = None) -> dict:
    hol = load_holidays()
    now = dt.datetime.now(TZ)
    quarter, rd = current_review(now.date())
    # 盤後 15:00 前用前一交易日
    upto = now.date() if now.hour >= 15 else now.date() - dt.timedelta(days=1)
    if cutoff is None:
        cutoff = latest_close_date(min(rd.cutoff, upto), hol)
    final = cutoff >= rd.cutoff
    latest = ROOT / "data" / "constituents" / "0050_latest.csv"   # 每日自動更新的實際持股
    members = set(pd.read_csv(latest if latest.exists() else ANCHOR, dtype=str)["code"])

    cfg = load_config()
    uni = build_universe(cutoff)
    res = apply_rules(uni, members, cfg)
    excluded = {c for c, w in res.reasons.items() if w.startswith(("人工排除", "流通率"))}
    elig = uni[~uni.code.isin(excluded)].reset_index(drop=True)
    elig["rank"] = range(1, len(elig) + 1)
    name = dict(zip(uni.code, uni.name))
    l816 = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    l816 = l816[(l816.quarter_0050 == quarter) & (l816.action == "add")]
    lead_map = {d: g.code.tolist() for d, g in l816.groupby("review_date")} or LEAD_009816
    lead = {c for v in lead_map.values() for c in v}
    prev_res = set(PREV_RESERVE.get(quarter, []))

    try:
        from .flags import disposition
        disp = {c: v for c, v in disposition(now.date()).items() if v["active"]}
    except Exception:  # 抓不到不影響預測
        disp = {}
    disp_txt = lambda c: f"處置中（至 {disp[c]['end']}）" if c in disp else ""

    rows = []
    for _, r in elig[(elig["rank"] >= 25) & (elig["rank"] <= 75)].iterrows():
        c = r.code
        rows.append({
            "rank": int(r["rank"]), "code": c, "name": r["name"], "close": r.close,
            "mcap": round(r.full_mcap / 1e8), "member": c in members,
            "tag": "add" if c in res.adds else "delete" if c in res.deletes else "reserve" if c in res.reserve else "",
            "prev_reserve": c in prev_res, "lead_009816": c in lead, "flag": disp_txt(c),
        })
    for c in res.deletes:  # 排名外的刪除也列入
        if c not in {x["code"] for x in rows}:
            rr = elig[elig.code == c]
            rows.append({"rank": int(rr["rank"].iloc[0]) if len(rr) else None, "code": c, "name": name.get(c, c),
                         "close": None, "mcap": None, "member": True, "tag": "delete",
                         "prev_reserve": False, "lead_009816": False})

    def item(c):
        why = res.reasons.get(c, "")
        if c in disp:
            why += f"；⚠️ {disp_txt(c)}，若被納入，生效日將延到解除處置後（規則 3.4.1）"
        return {"code": c, "name": name.get(c, c), "reason": why}

    prediction = {
        "generated_at": now.isoformat(timespec="minutes"),
        "quarter": quarter, "data_date": cutoff.isoformat(), "final": final,
        "dates": {k: getattr(rd, k).isoformat() for k in ("cutoff", "announce", "execution", "effective")},
        "adds": [item(c) for c in res.adds], "deletes": [item(c) for c in res.deletes],
        "reserve": [item(c) for c in res.reserve], "table": rows,
        "lead_009816": [{"date": d, "stocks": [{"code": c, "name": name.get(c, c)} for c in v]} for d, v in lead_map.items()],
    }

    # 事件研究
    es = pd.read_csv(ROOT / "reports" / "event_study_adds.csv", dtype={"code": str})
    paths = [eval(p, {"nan": float("nan")}) for p in es.path]
    al = pd.DataFrame([dict(zip(range(-len(p) + 1, 1), p)) for p in paths])
    def summary(df):
        return {"n": len(df), "gap": df.gap_open.mean(), "exec": df.excess_exec.mean(),
                "exec_median": df.excess_exec.median(), "win": float((df.excess_exec > 0).mean()),
                "from_next_open": df.excess_from_next_open.mean()}
    event = {
        "summary": {"all": summary(es), "pre2020": summary(es[es.quarter < "2020"]), "post2020": summary(es[es.quarter >= "2020"])},
        "avg_path": [{"t": int(k), "v": float(v)} for k, v in al.mean().sort_index().items()],
        "items": es.drop(columns="path").to_dict(orient="records"),
    }

    prediction["timing"] = build_timing(rd, hol, event, now.date())

    ann = pd.read_csv(ROOT / "data" / "announcements.csv", dtype=str)
    lead = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    pairs = lambda g, act: [{"code": r.code, "name": r["name"]} for _, r in g[g.action == act].iterrows()]
    quarters = sorted(set(ann.quarter) | set(lead.quarter_0050) | {quarter}, reverse=True)
    history = []
    for q in quarters:
        g, l = ann[ann.quarter == q], lead[lead.quarter_0050 == q]
        rdq = get_review_dates(int(q[:4]), int(q[-1]))
        entry = {"quarter": q, "announce": rdq.announce.isoformat(),
                 "adds": pairs(g, "add"), "deletes": pairs(g, "delete"), "official": len(g) > 0,
                 "lead": None}
        if q == quarter and not len(g):  # 本季尚未公告 → 放預測
            entry["adds"] = [{"code": x["code"], "name": x["name"]} for x in prediction["adds"]]
            entry["deletes"] = [{"code": x["code"], "name": x["name"]} for x in prediction["deletes"]]
        if len(l):
            entry["lead"] = {"date": l.review_date.iloc[0], "adds": pairs(l, "add"), "deletes": pairs(l, "delete")}
        history.append(entry)

    stale = []
    try:
        from .tip_top50 import export_tip
        tip = export_tip(now)
    except Exception as e:  # 009816 失敗 → 沿用上次的 tip.json
        print("009816 計算失敗，沿用上次資料：", e)
        tip = _load("tip.json")
        tip["stale"] = str(e)[:200]
        stale.append("009816 預測")

    # 被動資金買賣盤估算（第 8 項）
    from .flows import estimate
    price = dict(zip(uni.code, uni.close))
    def flows(index, adds, deletes):
        try:
            f = estimate(index, adds, deletes, price, now.date())
            for r in f["rows"]:
                r["name"] = name.get(r["code"], r["code"])
            return f
        except Exception as e:
            return {"error": str(e)}
    prediction["flows"] = flows("0050", res.adds, res.deletes)
    tip["flows"] = flows("009816", [x["code"] for x in tip["adds"]], [x["code"] for x in tip["deletes"]])
    if "error" in prediction["flows"]:
        stale.append("被動資金估算")
    prediction["tip"] = {k: tip.get(k) for k in ("review", "data_date", "final", "dates", "adds", "deletes", "timing", "flows")}
    prediction["stale"] = stale

    OUT.mkdir(parents=True, exist_ok=True)
    for fn, obj in [("prediction.json", prediction), ("event_study.json", event), ("history.json", history),
                    ("tip.json", tip)]:
        (OUT / fn).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=float).replace("NaN", "null"), encoding="utf-8")
    return prediction


def _load(fn: str) -> dict:
    f = OUT / fn
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff")
    a = ap.parse_args(argv)
    try:
        p = export(dt.date.fromisoformat(a.cutoff) if a.cutoff else None)
    except Exception as e:
        # 主資料來源（證交所）失敗：保留上次部署的資料照常發布，只標註未更新
        import traceback
        traceback.print_exc()
        p = _load("prediction.json")
        if not p:
            raise
        p["stale"] = ["全部（證交所資料抓取失敗，顯示上次結果）"]
        p["stale_error"] = str(e)[:200]
        p["stale_at"] = dt.datetime.now(TZ).isoformat(timespec="minutes")
        (OUT / "prediction.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
        print("⚠️ 預測重算失敗，沿用上次資料")
        return
    print(f"{p['quarter']} 資料日 {p['data_date']}（{'定案' if p['final'] else '暫定'}）納入 {[x['name'] for x in p['adds']]} 刪除 {[x['name'] for x in p['deletes']]}")


if __name__ == "__main__":
    main()
