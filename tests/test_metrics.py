import math

import pandas as pd
import pytest

from app.metrics import compute_metrics, fund_metrics


def series(navs):
    idx = pd.date_range("2024-01-31", periods=len(navs), freq="ME")
    return pd.Series(navs, index=idx, dtype=float)


def test_total_return_and_cagr():
    m = fund_metrics(series([100, 110, 121]))
    assert m["total_return"] == pytest.approx(0.21)
    # 2 monthly returns -> annualised over 12/2 = 6 periods
    assert m["cagr"] == pytest.approx(1.21 ** 6 - 1)


def test_constant_growth_has_no_sharpe():
    m = fund_metrics(series([100, 110, 121]))  # identical monthly returns -> zero vol
    assert m["volatility"] == pytest.approx(0, abs=1e-12)
    assert m["sharpe"] is None


def test_float_noise_does_not_create_a_huge_sharpe():
    # three identical 10% returns: std is ~1e-17 from rounding, not real volatility
    m = fund_metrics(series([100, 110, 121, 133.1]), risk_free=0.05)
    assert m["sharpe"] is None


def test_max_drawdown():
    m = fund_metrics(series([100, 120, 90, 110]))
    assert m["max_drawdown"] == pytest.approx(90 / 120 - 1)


def test_best_and_worst_month():
    m = fund_metrics(series([100, 120, 90, 110]))
    assert m["best_month"] == pytest.approx(110 / 90 - 1)
    assert m["worst_month"] == pytest.approx(-0.25)


def test_volatility_and_sharpe_formula():
    navs = [100, 102, 101, 105, 107]
    returns = pd.Series(navs).pct_change().dropna()
    expected_vol = returns.std(ddof=1) * math.sqrt(12)
    m = fund_metrics(series(navs), risk_free=0.05)
    assert m["volatility"] == pytest.approx(expected_vol)
    assert m["sharpe"] == pytest.approx((returns.mean() * 12 - 0.05) / expected_vol)


def _two_fund_frame():
    idx = pd.date_range("2024-01-31", periods=4, freq="ME")
    rows = []
    for fund, navs in {"A": [100, 110, 120, 130], "Bench": [100, 101, 102, 103]}.items():
        rows += [{"date": d, "fund": fund, "nav": n} for d, n in zip(idx, navs)]
    return pd.DataFrame(rows)


def test_compute_metrics_one_row_per_fund():
    out = compute_metrics(_two_fund_frame())
    assert set(out["fund"]) == {"A", "Bench"}
    assert "excess_return" not in out.columns


def test_excess_return_vs_benchmark():
    out = compute_metrics(_two_fund_frame(), benchmark="Bench").set_index("fund")
    assert out.loc["A", "excess_return"] == pytest.approx(0.30 - 0.03)
    assert out.loc["Bench", "excess_return"] == pytest.approx(0.0)


def test_unknown_benchmark_raises():
    with pytest.raises(ValueError, match="not found"):
        compute_metrics(_two_fund_frame(), benchmark="Nope")
