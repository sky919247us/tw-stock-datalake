import datetime as dt

import pytest

from tw50.calendar import get_review_dates

D = dt.date

CASES = [
    # (year, q, cutoff, announce, execution)
    (2025, 4, D(2025, 11, 24), D(2025, 12, 5), D(2025, 12, 19)),
    (2026, 1, D(2026, 2, 23), D(2026, 3, 6), D(2026, 3, 20)),
    (2026, 2, D(2026, 5, 25), D(2026, 6, 5), D(2026, 6, 18)),   # 6/19 端午休市 → 週四執行
    (2026, 3, D(2026, 8, 24), D(2026, 9, 4), D(2026, 9, 18)),
    (2026, 4, D(2026, 11, 23), D(2026, 12, 4), D(2026, 12, 18)),
]


@pytest.mark.parametrize("y,q,cutoff,announce,execution", CASES)
def test_review_dates(y, q, cutoff, announce, execution):
    r = get_review_dates(y, q)
    assert (r.cutoff, r.announce, r.execution) == (cutoff, announce, execution)
    assert r.effective > r.execution
