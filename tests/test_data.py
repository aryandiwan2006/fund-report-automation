import io

import pandas as pd
import pytest

from app.data import DataError, clean_nav_data, load_csv


def make(rows):
    return pd.DataFrame(rows, columns=["date", "fund", "nav"])


def monthly(fund, navs):
    dates = pd.date_range("2024-01-31", periods=len(navs), freq="ME")
    return [(d.date().isoformat(), fund, n) for d, n in zip(dates, navs)]


def test_missing_column_raises():
    with pytest.raises(DataError, match="nav"):
        clean_nav_data(pd.DataFrame({"date": ["2024-01-31"], "fund": ["A"]}))


def test_column_names_are_normalised():
    raw = pd.DataFrame(monthly("A", [100, 101, 102]), columns=[" Date ", "FUND", "Nav"])
    clean, issues = clean_nav_data(raw)
    assert list(clean.columns) == ["date", "fund", "nav"]
    assert issues == []


def test_bad_rows_are_dropped_and_reported():
    rows = monthly("A", [100, 101, 102, 103, 104, 105])
    rows[1] = (rows[1][0], "A", None)          # missing NAV
    rows[2] = ("not-a-date", "A", 102)         # bad date
    rows[3] = (rows[3][0], "A", -1)            # negative NAV
    clean, issues = clean_nav_data(make(rows))
    assert len(clean) == 3          # 6 rows, 3 bad ones dropped
    text = " ".join(issues)
    assert "invalid date" in text
    assert "missing or non-numeric NAV" in text
    assert "zero or below" in text


def test_duplicates_keep_last():
    rows = monthly("A", [100, 101, 102]) + [("2024-02-29", "A", 999)]
    clean, issues = clean_nav_data(make(rows))
    assert len(clean) == 3
    assert clean.loc[clean["date"] == "2024-02-29", "nav"].iloc[0] == 999
    assert any("duplicate" in i for i in issues)


def test_short_funds_are_excluded():
    rows = monthly("A", [100, 101, 102, 103]) + monthly("B", [50, 51])
    clean, issues = clean_nav_data(make(rows))
    assert set(clean["fund"]) == {"A"}
    assert any("B" in i for i in issues)


def test_non_monthly_data_is_flagged():
    dates = pd.date_range("2024-01-01", periods=5, freq="D")
    raw = make([(d.date().isoformat(), "A", 100 + i) for i, d in enumerate(dates)])
    _, issues = clean_nav_data(raw)
    assert any("monthly" in i for i in issues)


def test_everything_invalid_raises():
    with pytest.raises(DataError):
        clean_nav_data(make([("bad", "A", None)]))


def test_unreadable_csv_raises():
    with pytest.raises(DataError):
        load_csv(io.StringIO(""))
