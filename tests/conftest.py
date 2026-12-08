import io
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.api import create_app  # noqa: E402

SAMPLE = pathlib.Path(__file__).resolve().parents[1] / "sample_data"


@pytest.fixture
def app():
    return create_app(database_url="sqlite://")      # in-memory DB, isolated per test


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def sample_csv_bytes():
    return (SAMPLE / "sample_nav.csv").read_bytes()


@pytest.fixture
def messy_csv_bytes():
    return (SAMPLE / "sample_nav_messy.csv").read_bytes()


def upload(csv_bytes, **form):
    data = {"file": (io.BytesIO(csv_bytes), "nav.csv"), **form}
    return data
