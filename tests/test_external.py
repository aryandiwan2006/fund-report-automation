import pandas as pd
import pytest
import requests

from app.data import DataError
from app.external import (BASE_URL, ExternalAPIError, fetch_funds, fetch_scheme_nav,
                          parse_scheme_codes)


class FakeResponse:
    def __init__(self, status=200, payload=None, bad_json=False):
        self.status_code = status
        self._payload = payload
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    """Stands in for `requests`; records the URLs asked for."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        r = self.responses[url.rsplit("/", 1)[-1]]
        if isinstance(r, Exception):
            raise r
        return r


def daily_payload(name="Test Fund", start="2023-01-02", end="2024-12-31"):
    days = pd.bdate_range(start, end)
    rows = [{"date": d.strftime("%d-%m-%Y"), "nav": f"{100 + i * 0.1:.4f}"}
            for i, d in enumerate(days)]
    rows.reverse()                                   # the real API is newest first
    return {"meta": {"scheme_name": name}, "data": rows}


def test_parse_scheme_codes():
    assert parse_scheme_codes("120503, 100822  120503") == ["120503", "100822"]


@pytest.mark.parametrize("bad", ["", "abc", "123, x9", "1,2,3,4,5,6"])
def test_parse_scheme_codes_rejects_bad_input(bad):
    with pytest.raises(DataError):
        parse_scheme_codes(bad)


def test_fetch_converts_daily_to_month_end():
    session = FakeSession({"111": FakeResponse(payload=daily_payload("Alpha Fund"))})
    name, df = fetch_scheme_nav("111", session=session)
    assert session.calls == [BASE_URL + "111"]
    assert name == "Alpha Fund"
    assert list(df.columns) == ["date", "fund", "nav"]
    assert len(df) == 24                              # Jan 2023 .. Dec 2024
    assert df["date"].is_monotonic_increasing
    assert (df["date"].dt.is_month_end).all()
    # December 2024's NAV is the NAV of the last business day (31 Dec 2024)
    total_days = len(pd.bdate_range("2023-01-02", "2024-12-31"))
    assert df["nav"].iloc[-1] == pytest.approx(100 + (total_days - 1) * 0.1)


def test_not_found_is_a_data_error():
    with pytest.raises(DataError, match="not found"):
        fetch_scheme_nav("999", session=FakeSession({"999": FakeResponse(status=404)}))


def test_server_error_is_an_external_error():
    with pytest.raises(ExternalAPIError, match="500"):
        fetch_scheme_nav("1", session=FakeSession({"1": FakeResponse(status=500)}))


def test_network_failure_is_an_external_error():
    session = FakeSession({"1": requests.Timeout("timed out")})
    with pytest.raises(ExternalAPIError, match="Could not reach"):
        fetch_scheme_nav("1", session=session)


def test_invalid_json_is_an_external_error():
    with pytest.raises(ExternalAPIError, match="invalid JSON"):
        fetch_scheme_nav("1", session=FakeSession({"1": FakeResponse(bad_json=True)}))


def test_empty_data_is_a_data_error():
    resp = FakeResponse(payload={"meta": {}, "data": []})
    with pytest.raises(DataError, match="No NAV data"):
        fetch_scheme_nav("1", session=FakeSession({"1": resp}))


def test_fetch_funds_combines_and_disambiguates_names():
    session = FakeSession({
        "1": FakeResponse(payload=daily_payload("Same Name")),
        "2": FakeResponse(payload=daily_payload("Same Name")),
    })
    df, names = fetch_funds(["1", "2"], session=session)
    assert names == {"1": "Same Name", "2": "Same Name (2)"}
    assert set(df["fund"]) == {"Same Name", "Same Name (2)"}
