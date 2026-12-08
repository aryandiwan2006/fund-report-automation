"""Performance metrics for fund NAV series (monthly data)."""
from __future__ import annotations

import math

import pandas as pd

PERIODS_PER_YEAR = 12
MIN_VOLATILITY = 1e-9   # below this, volatility is floating-point noise, not risk


def _none_if_nan(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else x


def fund_metrics(nav: pd.Series, risk_free: float = 0.0) -> dict:
    """Metrics for one fund. `nav` is a date-sorted Series of NAV values.

    All return-type values are fractions (0.10 = 10%).
      total_return : last NAV / first NAV - 1
      cagr         : annualised compound growth rate
      volatility   : std dev of monthly returns * sqrt(12)
      sharpe       : (mean monthly return * 12 - risk_free) / volatility
      max_drawdown : worst peak-to-trough fall in NAV (negative number)
    """
    returns = nav.pct_change().dropna()
    n = len(returns)
    total_return = nav.iloc[-1] / nav.iloc[0] - 1
    cagr = (nav.iloc[-1] / nav.iloc[0]) ** (PERIODS_PER_YEAR / n) - 1
    vol = returns.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)
    sharpe = None
    if not math.isnan(vol) and vol > MIN_VOLATILITY:
        sharpe = (returns.mean() * PERIODS_PER_YEAR - risk_free) / vol
    drawdown = (nav / nav.cummax() - 1).min()
    return {
        "months": n,
        "total_return": float(total_return),
        "cagr": float(cagr),
        "volatility": _none_if_nan(float(vol)),
        "sharpe": _none_if_nan(sharpe),
        "max_drawdown": float(drawdown),
        "best_month": float(returns.max()),
        "worst_month": float(returns.min()),
    }


def compute_metrics(
    clean: pd.DataFrame, risk_free: float = 0.0, benchmark: str | None = None
) -> pd.DataFrame:
    """One row per fund. If `benchmark` names a fund in the data, adds an
    `excess_return` column = fund total return - benchmark total return."""
    rows = []
    for fund, grp in clean.groupby("fund"):
        grp = grp.sort_values("date")
        m = fund_metrics(grp.set_index("date")["nav"], risk_free)
        m["fund"] = fund
        m["start"] = grp["date"].iloc[0].date().isoformat()
        m["end"] = grp["date"].iloc[-1].date().isoformat()
        rows.append(m)
    out = pd.DataFrame(rows)
    cols = ["fund", "start", "end", "months", "total_return", "cagr",
            "volatility", "sharpe", "max_drawdown", "best_month", "worst_month"]
    out = out[cols]
    if benchmark:
        if benchmark not in set(out["fund"]):
            raise ValueError(f"Benchmark '{benchmark}' not found in the data.")
        bench = float(out.loc[out["fund"] == benchmark, "total_return"].iloc[0])
        out["excess_return"] = out["total_return"] - bench
    return out.reset_index(drop=True)
