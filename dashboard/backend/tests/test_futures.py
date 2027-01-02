"""台指期三大法人：OpenAPI 逐日累積（不連網）。"""
import asyncio
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import precompute_futures as pf  # noqa: E402
from app import tabs_impl as T  # noqa: E402


class Blob:
    def __init__(self, d=None): self.d = dict(d or {})

    def get(self, k):
        if k not in self.d:
            raise FileNotFoundError(k)
        return self.d[k]

    def put(self, k, v): self.d[k] = v


def rows(date, who=("外資及陸資", "投信", "自營商")):
    return T._insti_rows_from_openapi([
        {"Date": date, "ContractCode": c, "Item": w, "TradingVolume(Net)": "-1,547", "OpenInterest(Net)": "-102910"}
        for c in (T.TX, T.MTX) for w in who])


def patch(monkeypatch, insti, closes):
    async def a(force=False): return insti
    async def b(rng="1y"): return closes
    monkeypatch.setattr(T, "insti_latest", a)
    monkeypatch.setattr(T, "taiex_closes", b)


OLD = {pf.KEY: json.dumps({"days": [{"date": "2026-12-29", "foreign_oi": 1, "close": 9.0},
                                    {"date": "2026-12-30", "foreign_oi": 2, "close": None}]}).encode()}


def test_append_keeps_history(monkeypatch):
    patch(monkeypatch, rows("20261231"), {"2026-12-30": 10.0, "2026-12-31": 11.0})
    b = Blob(OLD)
    pf.run(None, b)
    pf.run(None, b)  # 重跑不重複
    d = json.loads(b.d[pf.KEY])["days"]
    assert [x["date"] for x in d] == ["2026-12-29", "2026-12-30", "2026-12-31"]
    assert d[1]["foreign_oi"] == 2 and d[1]["close"] == 10.0
    assert d[2]["foreign_oi"] == -102910 and d[2]["foreign_trade"] == -1547 and d[2]["close"] == 11.0
    assert len(json.loads(b.d[pf.DAY_KEY.format(date="2026-12-31")])["rows"]) == 6


def test_reports_gap(monkeypatch, capsys):
    patch(monkeypatch, rows("20270105"), {"2026-12-31": 1.0, "2027-01-04": 1.0, "2027-01-05": 1.0})
    pf.run(None, Blob(OLD))
    assert "缺 2 個交易日" in capsys.readouterr().out


@pytest.mark.parametrize("insti", [[], rows("20261231", ("投信",))])
def test_bad_source_never_overwrites(monkeypatch, insti):
    patch(monkeypatch, insti, {})
    b = Blob(OLD)
    with pytest.raises(RuntimeError):
        pf.run(None, b)
    assert b.d == OLD


@pytest.mark.parametrize("bad", [{"Date": ""}, {"TradingVolume(Net)": None}, {"OpenInterest(Net)": "-"}])
def test_missing_fields_dropped_not_zero(bad):
    r = {"Date": "20261231", "ContractCode": T.TX, "TradingVolume(Net)": "0", "OpenInterest(Net)": "5"}
    ok = [{**r, "Item": w} for w in T.WHO]
    assert T.insti_complete(T._insti_rows_from_openapi(ok))  # 真正的 0 仍有效
    assert not T.insti_complete(T._insti_rows_from_openapi(ok[:2] + [{**ok[2], **bad}]))


def test_corrupt_history_not_overwritten(monkeypatch):
    patch(monkeypatch, rows("20261231"), {})
    b = Blob({pf.KEY: b"{bad"})
    with pytest.raises(ValueError):
        pf.run(None, b)
    assert b.d == {pf.KEY: b"{bad"}


def test_read_error_not_treated_as_missing(monkeypatch):
    patch(monkeypatch, rows("20261231"), {})

    class E(Exception):
        response = {"Error": {"Code": "InternalError"}}

    class Bad(Blob):
        def get(self, k): raise E()
    b = Bad()
    with pytest.raises(E):
        pf.run(None, b)
    assert b.d == {}


def test_first_run_without_history(monkeypatch):
    patch(monkeypatch, rows("20261231"), {})
    b = Blob()
    pf.run(None, b)
    assert json.loads(b.d[pf.KEY])["count"] == 1


def test_by_date(monkeypatch):
    seen = []

    class St:
        def precomputed(self, n):
            seen.append(n)
            return {"rows": [1]} if n == "futures_insti/2026-12-31" else None
    monkeypatch.setattr(T, "_st", lambda: St())
    assert asyncio.run(T.insti_by_date("2026-12-31")) == [1]
    assert asyncio.run(T.insti_by_date("2026-12-30")) is None
    assert asyncio.run(T.insti_by_date("../../x")) is None and len(seen) == 2
