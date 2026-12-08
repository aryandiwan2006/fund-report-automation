"""Third-party API integration: Indian mutual fund NAVs from MFapi.in.

MFapi.in is a free, public, community-run API built on AMFI data:
    GET https://api.mfapi.in/mf/{scheme_code}
returns {"meta": {"scheme_name": ...}, "data": [{"date": "dd-mm-yyyy", "nav": "..."}]}
newest first, with DAILY NAVs. We convert them to month-end NAVs so they can go
through the same cleaning/metrics/report pipeline as an uploaded CSV.
"""
from __future__ import annotations

import re

import pandas as pd
import requests

from .data import DataError

BASE_URL = "https://api.mfapi.in/mf/"
MAX_SCHEMES = 5
TIMEOUT_SECONDS = 10


class ExternalAPIError(RuntimeError):
    """The third-party service was unreachable or returned something unusable."""


def parse_scheme_codes(raw: str) -> list[str]:
    """'120503, 100822' -> ['120503', '100822'] (validated, de-duplicated)."""
    codes = [c for c in re.split(r"[,\s]+", raw or "") if c]
    if not codes:
        raise DataError("Provide at least one scheme code.")
    for c in codes:
        if not re.fullmatch(r"\d{1,8}", c):
            raise DataError(f"Invalid scheme code '{c}': codes are numeric.")
    codes = list(dict.fromkeys(codes))  # drop duplicates, keep order
    if len(codes) > MAX_SCHEMES:
        raise DataError(f"At most {MAX_SCHEMES} scheme codes per request.")
    return codes


def fetch_scheme_nav(code: str, session=None, timeout: float = TIMEOUT_SECONDS):
    """Return (scheme_name, month-end NAV DataFrame[date, fund, nav]) for one scheme."""
    http = session or requests
    try:
        resp = http.get(BASE_URL + code, timeout=timeout)
    except requests.RequestException as exc:
        raise ExternalAPIError(f"Could not reach MFapi.in: {exc}") from exc

    if resp.status_code == 404:
        raise DataError(f"Scheme code {code} was not found.")
    if resp.status_code != 200:
        raise ExternalAPIError(f"MFapi.in returned HTTP {resp.status_code} for {code}.")
    try:
        payload = resp.json()
    except ValueError as exc:
        raise ExternalAPIError("MFapi.in returned invalid JSON.") from exc

    rows = payload.get("data") if isinstance(payload, dict) else None
    if not rows:
        raise DataError(f"No NAV data returned for scheme code {code}.")

    daily = pd.DataFrame(rows)
    daily["date"] = pd.to_datetime(daily["date"], format="%d-%m-%Y", errors="coerce")
    daily["nav"] = pd.to_numeric(daily["nav"], errors="coerce")
    daily = daily.dropna(subset=["date", "nav"]).sort_values("date")
    if daily.empty:
        raise DataError(f"No usable NAV data for scheme code {code}.")

    monthly = daily.set_index("date")["nav"].resample("ME").last().dropna()
    name = (payload.get("meta") or {}).get("scheme_name") or f"Scheme {code}"
    out = monthly.reset_index()
    out["fund"] = name
    return name, out[["date", "fund", "nav"]]


def fetch_funds(codes: list[str], session=None):
    """Fetch several schemes. Returns (combined DataFrame, {code: fund name})."""
    frames, names, used = [], {}, set()
    for code in codes:
        name, frame = fetch_scheme_nav(code, session=session)
        if name in used:                       # two codes with the same name
            name = f"{name} ({code})"
            frame["fund"] = name
        used.add(name)
        names[code] = name
        frames.append(frame)
    return pd.concat(frames, ignore_index=True), names
