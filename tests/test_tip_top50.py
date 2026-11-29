import datetime as dt

import pytest

from tw50.tip_top50 import members_before, predict, tip_review_dates

D = dt.date

# Official 009816 effective dates in 2026 (from news reports); used to check the date rules
DATES = [
    (2026, 2, D(2026, 1, 30), D(2026, 2, 10), D(2026, 2, 26)),
    (2026, 5, D(2026, 4, 30), D(2026, 5, 12), D(2026, 5, 19)),
    (2026, 8, D(2026, 7, 31), D(2026, 8, 11), D(2026, 8, 18)),
    (2026, 11, D(2026, 10, 30), D(2026, 11, 10), D(2026, 11, 17)),
]


@pytest.mark.parametrize("y,m,cutoff,base,eff", DATES)
def test_tip_dates(y, m, cutoff, base, eff):
    t = tip_review_dates(y, m)
    assert (t.cutoff, t.base, t.effective) == (cutoff, base, eff)


def test_members_count():
    for r in ["2026-02", "2026-05", "2026-08", "2026-11", "2027-02"]:
        assert len(members_before(r)) == 50, r


@pytest.mark.network
@pytest.mark.parametrize("review,cutoff,adds,deletes", [
    ("2026-11", D(2026, 10, 30), {"1301", "1326", "3189"}, {"3481", "3665", "4904"}),
    ("2026-08", D(2026, 7, 31), {"2395", "3481", "6446"}, {"2449", "3661", "6515"}),
    ("2026-05", D(2026, 4, 30), {"2344", "2408", "4958", "6515"}, {"1519", "2379", "2395", "6446"}),
])
def test_tip_backtest(review, cutoff, adds, deletes):
    r = predict(cutoff, members_before(review))
    assert set(r["adds"]) == adds and set(r["deletes"]) == deletes


@pytest.mark.network
@pytest.mark.xfail(strict=True, reason="Known gap: 南亞's P/E shows as '-' on 1/30, so the profit proxy excludes it; officially added (和泰車 was predicted instead)")
def test_tip_backtest_2026_02():
    r = predict(D(2026, 1, 30), members_before("2026-02"))
    assert "1303" in r["adds"]
