"""Loading, cleaning and validating fund NAV data.

Expected CSV columns (case-insensitive): date, fund, nav
One row per fund per period (the metrics assume MONTHLY data).
"""
from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = {"date", "fund", "nav"}
MIN_OBSERVATIONS = 3


class DataError(ValueError):
    """Raised when the input data cannot be used."""


def load_csv(source) -> pd.DataFrame:
    """Read a CSV from a path or file-like object."""
    try:
        return pd.read_csv(source)
    except Exception as exc:  # unreadable / empty / not a CSV
        raise DataError(f"Could not read the CSV file: {exc}") from exc


def clean_nav_data(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Return (clean_df, issues).

    Cleaning steps, each logged in `issues` when it changes the data:
      1. normalise column names and check required columns
      2. drop rows with unparseable dates
      3. drop rows with missing / non-numeric NAV
      4. drop rows with NAV <= 0
      5. drop duplicate (fund, date) rows, keeping the last one
      6. drop funds with fewer than MIN_OBSERVATIONS rows
      7. warn if the data does not look monthly
    """
    df = raw.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise DataError(f"Missing required column(s): {', '.join(sorted(missing))}")

    df = df[["date", "fund", "nav"]]
    issues: list[str] = []

    df["fund"] = df["fund"].astype(str).str.strip()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    n = int(df["date"].isna().sum())
    if n:
        issues.append(f"Dropped {n} row(s) with an invalid date.")
        df = df.dropna(subset=["date"])

    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    n = int(df["nav"].isna().sum())
    if n:
        issues.append(f"Dropped {n} row(s) with a missing or non-numeric NAV.")
        df = df.dropna(subset=["nav"])

    n = int((df["nav"] <= 0).sum())
    if n:
        issues.append(f"Dropped {n} row(s) with a NAV of zero or below.")
        df = df[df["nav"] > 0]

    n = int(df.duplicated(subset=["fund", "date"], keep="last").sum())
    if n:
        issues.append(f"Removed {n} duplicate fund/date row(s) (kept the last).")
        df = df.drop_duplicates(subset=["fund", "date"], keep="last")

    counts = df.groupby("fund")["nav"].count()
    too_short = sorted(counts[counts < MIN_OBSERVATIONS].index)
    if too_short:
        issues.append(
            f"Excluded fund(s) with fewer than {MIN_OBSERVATIONS} data points: "
            + ", ".join(too_short)
        )
        df = df[~df["fund"].isin(too_short)]

    if df.empty:
        raise DataError("No usable data left after cleaning.")

    df = df.sort_values(["fund", "date"]).reset_index(drop=True)

    gaps = df.groupby("fund")["date"].diff().dt.days.dropna()
    if len(gaps) and not 25 <= gaps.median() <= 35:
        issues.append(
            "Data does not look monthly (median gap "
            f"{gaps.median():.0f} days); annualised figures assume monthly data."
        )

    return df, issues
