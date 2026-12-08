import datetime as dt

from tw50.backtest5y import available_reports


def test_available_reports_respects_deadlines():
    # 2022-02-18：2021 年報（3/31 期限）尚未公告 → 最新為 2021Q3
    assert available_reports(dt.date(2022, 2, 18), 2) == [(2021, 3), (2021, 2)]
    # 2026-11-20：Q3 期限 11/14 已過
    assert available_reports(dt.date(2026, 11, 20), 1) == [(2026, 3)]
    # 2024-05-15 當天：Q1 尚未計入（需嚴格早於預測日）
    assert available_reports(dt.date(2024, 5, 15), 1) == [(2023, 4)]
