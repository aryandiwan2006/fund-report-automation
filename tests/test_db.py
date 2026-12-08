import pandas as pd
import pytest

from app import db
from app.metrics import compute_metrics


@pytest.fixture
def engine():
    eng = db.make_engine("sqlite://")
    db.init_db(eng)
    return eng


def metrics_frame(benchmark=None):
    idx = pd.date_range("2024-01-31", periods=4, freq="ME")
    rows = []
    for fund, navs in {"A": [100, 110, 121, 133.1], "B": [100, 99, 101, 100]}.items():
        rows += [{"date": d, "fund": fund, "nav": n} for d, n in zip(idx, navs)]
    return compute_metrics(pd.DataFrame(rows), risk_free=0.05, benchmark=benchmark)


def test_save_and_get_run(engine):
    run_id = db.save_run(engine, source="csv", label="nav.csv", risk_free_pct=5.0,
                         benchmark="B", issues=["Dropped 1 row"], metrics=metrics_frame("B"))
    run = db.get_run(engine, run_id)
    assert run["source"] == "csv" and run["label"] == "nav.csv"
    assert run["benchmark"] == "B"
    assert run["data_quality_notes"] == ["Dropped 1 row"]
    assert {m["fund"] for m in run["metrics"]} == {"A", "B"}
    a = next(m for m in run["metrics"] if m["fund"] == "A")
    assert a["total_return"] == pytest.approx(0.331)
    assert a["excess_return"] == pytest.approx(0.331 - 0.0)


def test_nan_values_are_stored_as_null(engine):
    # fund A has identical monthly returns -> zero volatility -> no Sharpe ratio
    run_id = db.save_run(engine, source="csv", label="x", risk_free_pct=0, benchmark=None,
                         issues=[], metrics=metrics_frame())
    a = next(m for m in db.get_run(engine, run_id)["metrics"] if m["fund"] == "A")
    assert a["sharpe"] is None
    assert a["excess_return"] is None                # no benchmark chosen


def test_list_runs_is_newest_first_and_limited(engine):
    ids = [db.save_run(engine, source="csv", label=f"f{i}", risk_free_pct=0, benchmark=None,
                       issues=[], metrics=metrics_frame()) for i in range(3)]
    runs = db.list_runs(engine, limit=2)
    assert [r["id"] for r in runs] == [ids[2], ids[1]]
    assert runs[0]["funds"] == 2


def test_missing_run_returns_none(engine):
    assert db.get_run(engine, 12345) is None
