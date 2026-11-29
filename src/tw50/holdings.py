"""ETF 每日持股 → data/constituents/{etf}_latest.csv；偵測成分股變動並自動對答案。
python -m tw50.holdings            # 更新並印出變動
python -m tw50.holdings --notify   # 有變動時推播（Telegram / LINE），並寫回 announcements

來源：MoneyDJ「全部持股」頁（每日更新，附代號）。"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
CDIR = ROOT / "data" / "constituents"
UA = {"User-Agent": "Mozilla/5.0 tw-stock-datalake"}
ETFS = {"0050": "data/announcements.csv", "009816": "data/announcements_009816.csv"}


def fetch(etf: str) -> tuple[str, pd.DataFrame]:
    r = requests.get(f"https://www.moneydj.com/ETF/X/Basic/Basic0007B.xdjhtm?etfid={etf}.TW", headers=UA, timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    h = r.text
    m = re.search(r"資料日期[：:]\s*(\d{4})/(\d{2})/(\d{2})", h)
    date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    rows = re.findall(r'<td class="col05">(?:<a[^>]*>)?([^<(]+)\((\d{4,6})\.TW\)</a>?</td>'
                      r'\s*<td class="col06">([\d.,]+)</td>\s*<td class="col07">([\d,]+)</td>', h)
    df = pd.DataFrame([{"code": c, "name": n.strip(), "weight": float(w.replace(",", "")) / 100,
                        "held": float(q.replace(",", ""))} for n, c, w, q in rows]).drop_duplicates("code")
    if len(df) < 45:  # 防呆：解析失敗或頁面改版
        raise RuntimeError(f"{etf} 持股只解析到 {len(df)} 檔，可能頁面改版")
    return date, df


def update(etf: str) -> dict | None:
    """回傳 {date, adds, deletes} 或 None（無變動）。"""
    date, df = fetch(etf)
    latest = CDIR / f"{etf}_latest.csv"
    prev = pd.read_csv(latest, dtype=str) if latest.exists() else None
    CDIR.mkdir(parents=True, exist_ok=True)
    meta = CDIR / f"{etf}_latest.json"
    old_date = json.loads(meta.read_text(encoding="utf-8"))["date"] if meta.exists() else ""
    a, b = (set(prev.code) if prev is not None else set()), set(df.code)
    if a == b:  # 沒變動就不寫檔，避免每天產生無意義的 commit
        return None
    df[["code", "name"]].to_csv(latest, index=False, encoding="utf-8")
    meta.write_text(json.dumps({"date": date, "count": len(df)}, ensure_ascii=False), encoding="utf-8")
    if prev is None:
        return None
    name = {**dict(zip(prev.code, prev.name)), **dict(zip(df.code, df.name))}
    return {"etf": etf, "date": date, "prev_date": old_date,
            "adds": [{"code": c, "name": name[c]} for c in sorted(b - a)],
            "deletes": [{"code": c, "name": name[c]} for c in sorted(a - b)]}


def score(change: dict) -> str:
    """與網頁上一次的預測比對（site/data/prediction.json）。"""
    p = ROOT / "site" / "data" / "prediction.json"
    if not p.exists():
        return "（找不到預測檔，無法比對）"
    pred = json.loads(p.read_text(encoding="utf-8"))
    src = pred if change["etf"] == "0050" else pred.get("tip", {})
    pa, pd_ = {x["code"] for x in src.get("adds", [])}, {x["code"] for x in src.get("deletes", [])}
    aa, ad = {x["code"] for x in change["adds"]}, {x["code"] for x in change["deletes"]}
    nm = {x["code"]: x["name"] for x in src.get("adds", []) + src.get("deletes", []) + change["adds"] + change["deletes"]}
    f = lambda s: "、".join(nm.get(c, c) for c in sorted(s)) or "無"
    return "\n".join([
        f"納入命中 {len(aa & pa)}/{len(aa)}；刪除命中 {len(ad & pd_)}/{len(ad)}",
        f"漏判納入：{f(aa - pa)}；誤判納入：{f(pa - aa)}",
        f"漏判刪除：{f(ad - pd_)}；誤判刪除：{f(pd_ - ad)}",
    ])


def record(change: dict) -> None:
    """寫回 announcements（季別依生效月份推算）。"""
    d = dt.date.fromisoformat(change["date"])
    path = ROOT / ETFS[change["etf"]]
    ann = pd.read_csv(path, dtype=str)
    rows = []
    if change["etf"] == "0050":
        q = f"{d.year}Q{(d.month - 1) // 3 + 1}"
        if (ann.quarter == q).any():
            return  # 已有該季紀錄
        rows = [{"quarter": q, "action": act, "code": x["code"], "name": x["name"]}
                for act, xs in (("add", change["adds"]), ("delete", change["deletes"])) for x in xs]
    else:
        ym = change["date"][:7]
        if ann.review_date.str[:7].eq(ym).any():
            return
        q = f"{d.year}Q{(d.month - 2) // 3 + 1}"  # 2/5/8/11 月 → 對應 0050 的 Q1/Q2/Q3/Q4
        rows = [{"review_date": change["date"], "quarter_0050": q, "action": act, "code": x["code"], "name": x["name"]}
                for act, xs in (("add", change["adds"]), ("delete", change["deletes"])) for x in xs]
    pd.concat([ann, pd.DataFrame(rows)]).to_csv(path, index=False, encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--notify", action="store_true")
    a = ap.parse_args(argv)
    msgs = []
    for etf in ETFS:
        try:
            ch = update(etf)
        except Exception as e:
            msgs.append(f"⚠️ {etf} 持股抓取失敗：{e}")
            continue
        if not ch:
            print(etf, "成分股無變動")
            continue
        names = lambda xs: "、".join(f"{x['name']}({x['code']})" for x in xs) or "無"
        msg = "\n".join([f"🔔 {etf} 成分股已變動（持股資料日 {ch['date']}）",
                         f"新增：{names(ch['adds'])}", f"移除：{names(ch['deletes'])}", "", "與預測比對：", score(ch)])
        print(msg)
        msgs.append(msg)
        if a.notify:
            record(ch)
    if a.notify and msgs:
        sys.path.insert(0, str(ROOT / "tools"))
        from push import send_all
        send_all("\n\n".join(msgs) + "\n\n（規則重建，非投資建議）")


if __name__ == "__main__":
    main()
