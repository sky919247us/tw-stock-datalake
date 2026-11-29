"""CLI：python -m tw50.predict --cutoff 2026-11-23 [--quarter 2026Q4]"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import pandas as pd

from .constituents import ANCHOR, members_before
from .rank import build_universe
from .rules import apply_rules, load_config

ROOT = Path(__file__).resolve().parents[2]
LEAD_009816 = {"1301", "1326", "3189"}  # 009816 於 2026-11-17 新納入：台塑、台化、景碩
PREV_RESERVE = {"1301", "3481", "3189", "2379", "2615"}  # 2026Q3 公告候補


def quarter_of(d: dt.date) -> str:
    return f"{d.year}Q{(d.month - 1) // 3 + 1 if d.month % 3 else d.month // 3}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", required=True)
    ap.add_argument("--quarter", help="如 2026Q4；未給則依截止日推算下一個審核月")
    a = ap.parse_args(argv)
    cutoff = dt.date.fromisoformat(a.cutoff)
    quarter = a.quarter or f"{cutoff.year}Q{(cutoff.month - 1) // 3 + 1}"
    members = members_before(quarter) if quarter <= "2026Q3" else set(pd.read_csv(ANCHOR, dtype=str)["code"])

    cfg = load_config()
    uni = build_universe(cutoff)
    res = apply_rules(uni, members, cfg)

    # 報表排名用「合格母體」排名（扣除人工/流通率排除）
    excluded = {c for c, why in res.reasons.items() if why.startswith(("人工排除", "流通率"))}
    elig = uni[~uni.code.isin(excluded)].reset_index(drop=True)
    elig["rank"] = range(1, len(elig) + 1)
    name = dict(zip(uni.code, uni.name))

    def fmt(codes):
        return "、".join(f"{name.get(c, c)}({c})" for c in codes) or "（無）"

    lines = [
        f"# {quarter} 台灣50 成分股預測",
        "",
        f"- 資料截止日：{cutoff}（收盤價 × 最新發行股數快照，近似值）",
        f"- 產生時間：{dt.datetime.now():%Y-%m-%d %H:%M}",
        "- ⚠️ 流通率、流動性、處置股狀態尚未納入；非投資建議。",
        "",
        "## 預測結果",
        "",
        f"- **納入**：{fmt(res.adds)}",
        f"- **刪除**：{fmt(res.deletes)}",
        f"- **候補**：{fmt(res.reserve)}",
        "",
        "### 判定理由",
        "",
    ]
    for c in res.adds + res.deletes:
        lines.append(f"- {name.get(c, c)}({c})：{res.reasons.get(c, '')}")
    ex = [c for c in excluded if c in set(uni.code[:80])]
    if ex:
        lines += ["", "### 被排除的高市值股", ""]
        lines += [f"- {name.get(c, c)}({c})：{res.reasons[c]}" for c in ex if c in set(uni.code[:80])]
    lines += [
        "",
        "## 第 30–70 名",
        "",
        "| 排名 | 代號 | 名稱 | 收盤 | 總市值(億) | 成分股 | 預測 | 上季候補 | 009816 新納入 |",
        "|---:|---|---|---:|---:|:-:|:-:|:-:|:-:|",
    ]
    for _, r in elig[(elig["rank"] >= 30) & (elig["rank"] <= 70)].iterrows():
        c = r.code
        tag = "納入" if c in res.adds else "刪除" if c in res.deletes else "候補" if c in res.reserve else ""
        lines.append(
            f"| {r['rank']} | {c} | {r['name']} | {r.close:,.2f} | {r.full_mcap / 1e8:,.0f} | "
            f"{'●' if c in members else ''} | {tag} | {'●' if c in PREV_RESERVE else ''} | {'●' if c in LEAD_009816 else ''} |"
        )
    out = ROOT / "reports" / f"{quarter}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"納入：{fmt(res.adds)}\n刪除：{fmt(res.deletes)}\n候補：{fmt(res.reserve)}\n報表：{out}")
    return res


if __name__ == "__main__":
    main()
