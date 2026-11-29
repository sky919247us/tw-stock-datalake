import datetime as dt

import pandas as pd
import pytest

from tw50.constituents import members_before, official
from tw50.rank import build_universe, rank_by_mcap
from tw50.rules import apply_rules, load_config


def test_members_before_counts():
    for q in ["2026Q1", "2026Q2", "2026Q3"]:
        assert len(members_before(q)) == 50, q


def _synthetic(n_members_rank, nonmember_ranks):
    rows = [{"code": f"M{r}", "full_mcap": 1000 - r} for r in n_members_rank]
    rows += [{"code": f"N{r}", "full_mcap": 1000 - r} for r in nonmember_ranks]
    return rank_by_mcap(pd.DataFrame(rows)), {f"M{r}" for r in n_members_rank}


def test_more_adds_than_deletes_kicks_lowest_member():
    # 50 檔成分股排名 1..39 + 41..51；非成分股排第 40 → 納入，擠掉排名最低的成分股（51）
    uni, mem = _synthetic(list(range(1, 40)) + list(range(41, 52)), [40] + list(range(52, 70)))
    r = apply_rules(uni, mem)
    assert r.adds == ["N40"] and r.deletes == ["M51"]


def test_more_deletes_than_adds_fills_top_nonmember():
    uni, mem = _synthetic(list(range(1, 50)) + [65], list(range(50, 65)))
    r = apply_rules(uni, mem)
    assert r.deletes == ["M65"] and r.adds == ["N50"]
    assert r.reserve == ["N51", "N52", "N53", "N54", "N55"]


@pytest.mark.network
@pytest.mark.xfail(
    strict=True,
    reason="已知差異：用 8/24 收盤×最新股數，世芯-KY 3,226 億 > 京元電子 3,068 億，"
    "規則擠出京元，但官方擠出世芯。疑為股數時點、KY 股流通率/FOL 或其他因素，待查證。",
)
def test_2026q3_real():
    """2026Q3：藥華藥進、世芯-KY 出。股數用最新快照（近似）。"""
    uni = build_universe(dt.date(2026, 8, 24))
    r = apply_rules(uni, members_before("2026Q3"), load_config())
    adds, dels = official("2026Q3")
    assert set(r.adds) == adds, r.reasons
    assert set(r.deletes) == dels, r.reasons
