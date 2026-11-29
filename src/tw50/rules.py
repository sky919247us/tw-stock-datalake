"""緩衝區、固定 50 檔、候補（規則 6.2.1 / 6.3 / 6.4，門檻見 config.yaml）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


@dataclass
class Result:
    adds: list[str]
    deletes: list[str]
    reserve: list[str]
    reasons: dict[str, str] = field(default_factory=dict)


def freefloat_ok(row, is_member: bool, cfg: dict) -> tuple[bool, str]:
    ff = cfg["freefloat"]
    ratio = row.get("freefloat", ff["default_ratio"])
    if pd.isna(ratio):
        ratio = ff["default_ratio"]
    if ratio <= ff["exclude_max"]:
        return False, f"流通率 {ratio:.1%} ≤ 5%"
    if ratio <= ff["low_band_max"]:
        if ff["mode"] == "strict_15" and not is_member:
            return False, f"流通率 {ratio:.1%} ≤ 15%（strict_15）"
        usd = row["full_mcap"] / cfg["fx"]["usd_twd"]
        need = ff["low_band_delete_usd"] if is_member else ff["low_band_add_usd"]
        if usd < need:
            return False, f"流通率 {ratio:.1%} 且市值 {usd/1e9:.2f}B USD 未達門檻"
    return True, ""


def apply_rules(uni: pd.DataFrame, members: set[str], cfg: dict | None = None) -> Result:
    """uni：含 code、full_mcap、rank（可選 freefloat）。members：現有成分股代號。"""
    cfg = cfg or load_config()
    rc = cfg["rank"]
    reasons: dict[str, str] = {}
    ok_rows = []
    forced_deletes = []
    manual = {str(k): v for k, v in (cfg.get("manual_exclude") or {}).items()}
    for _, row in uni.iterrows():
        is_m = row["code"] in members
        if row["code"] in manual:
            ok, why = False, "人工排除：" + manual[row["code"]]
        else:
            ok, why = freefloat_ok(row, is_m, cfg)
        if ok:
            ok_rows.append(row)
        else:
            reasons[row["code"]] = why
            if is_m:
                forced_deletes.append(row["code"])
    elig = pd.DataFrame(ok_rows).sort_values("full_mcap", ascending=False).reset_index(drop=True)
    elig["rank"] = range(1, len(elig) + 1)
    elig["is_member"] = elig["code"].isin(members)

    # 不在母體中的成分股（下市、全額交割等）也刪除
    missing = [c for c in members if c not in set(uni["code"])]
    for c in missing:
        reasons[c] = "不在合格母體"
    deletes = forced_deletes + missing

    adds = elig[~elig.is_member & (elig["rank"] <= rc["add_max"])]["code"].tolist()
    for c in adds:
        reasons[c] = f"非成分股排名 {int(elig.loc[elig.code == c, 'rank'].iloc[0])} ≤ {rc['add_max']}"
    rank_del = elig[elig.is_member & (elig["rank"] >= rc["delete_min"])]["code"].tolist()
    for c in rank_del:
        reasons[c] = f"成分股排名 {int(elig.loc[elig.code == c, 'rank'].iloc[0])} ≥ {rc['delete_min']}"
    deletes += rank_del

    n = rc["index_size"] - len(members) + len(deletes) - len(adds)
    if n < 0:  # 進多出少 → 刪排名最低的現有成分股
        pool = elig[elig.is_member & ~elig.code.isin(deletes)].sort_values("rank", ascending=False)
        extra = pool["code"].head(-n).tolist()
        for c in extra:
            reasons[c] = f"固定 50 檔：排名 {int(elig.loc[elig.code == c, 'rank'].iloc[0])} 為最低成分股被擠出"
        deletes += extra
    elif n > 0:  # 出多進少 → 補排名最高的非成分股
        pool = elig[~elig.is_member & ~elig.code.isin(adds)].sort_values("rank")
        extra = pool["code"].head(n).tolist()
        for c in extra:
            reasons[c] = f"固定 50 檔：排名 {int(elig.loc[elig.code == c, 'rank'].iloc[0])} 最高非成分股遞補"
        adds += extra

    reserve = (
        elig[~elig.is_member & ~elig.code.isin(adds)].sort_values("rank")["code"].head(rc["reserve_count"]).tolist()
    )
    return Result(adds, deletes, reserve, reasons)
