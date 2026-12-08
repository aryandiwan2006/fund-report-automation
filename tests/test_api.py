import io

from conftest import upload


def test_health(client):
    assert client.get("/api/health").get_json() == {"status": "ok"}


def test_index_serves_frontend(client):
    r = client.get("/")
    assert r.status_code == 200 and b"Fund Report Automation" in r.data


def test_metrics_endpoint(client, sample_csv_bytes):
    r = client.post("/api/metrics", data=upload(sample_csv_bytes, risk_free_pct="6.5",
                    benchmark="Benchmark Index"), content_type="multipart/form-data")
    body = r.get_json()
    assert r.status_code == 200
    assert len(body["metrics"]) == 4
    assert "excess_return" in body["metrics"][0]
    assert body["data_quality_notes"] == []


def test_metrics_endpoint_reports_cleaning(client, messy_csv_bytes):
    r = client.post("/api/metrics", data=upload(messy_csv_bytes),
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert len(r.get_json()["data_quality_notes"]) >= 3


def test_report_docx(client, sample_csv_bytes):
    r = client.post("/api/report?format=docx", data=upload(sample_csv_bytes),
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.data[:2] == b"PK" and "wordprocessingml" in r.mimetype


def test_report_pptx(client, sample_csv_bytes):
    r = client.post("/api/report?format=pptx", data=upload(sample_csv_bytes),
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.data[:2] == b"PK" and "presentationml" in r.mimetype


def test_missing_file_is_400(client):
    r = client.post("/api/metrics", data={}, content_type="multipart/form-data")
    assert r.status_code == 400 and "error" in r.get_json()


def test_bad_csv_is_400(client):
    r = client.post("/api/metrics", data=upload(b"a,b\n1,2\n"),
                    content_type="multipart/form-data")
    assert r.status_code == 400 and "Missing required" in r.get_json()["error"]


def test_bad_format_and_bad_benchmark_are_400(client, sample_csv_bytes):
    r = client.post("/api/report?format=pdf", data=upload(sample_csv_bytes),
                    content_type="multipart/form-data")
    assert r.status_code == 400
    r = client.post("/api/metrics", data=upload(sample_csv_bytes, benchmark="Nope"),
                    content_type="multipart/form-data")
    assert r.status_code == 400


# ---------- scheme codes (third-party API) and stored runs ----------

import pandas as pd  # noqa: E402

from app.external import ExternalAPIError  # noqa: E402


def _fake_fetch(codes, session=None):
    idx = pd.date_range("2023-01-31", periods=24, freq="ME")
    rows, names = [], {}
    for k, code in enumerate(codes):
        name = f"Scheme {code}"
        names[code] = name
        rows += [{"date": d, "fund": name, "nav": 100 * (1 + 0.01 * (k + 1)) ** i + i}
                 for i, d in enumerate(idx)]
    return pd.DataFrame(rows), names


def test_metrics_from_scheme_codes(client, monkeypatch):
    monkeypatch.setattr("app.api.fetch_funds", _fake_fetch)
    r = client.post("/api/metrics", data={"scheme_codes": "111, 222", "benchmark": "222"},
                    content_type="multipart/form-data")
    body = r.get_json()
    assert r.status_code == 200
    assert {m["fund"] for m in body["metrics"]} == {"Scheme 111", "Scheme 222"}
    assert "excess_return" in body["metrics"][0]      # benchmark given as a code worked


def test_report_from_scheme_codes(client, monkeypatch):
    monkeypatch.setattr("app.api.fetch_funds", _fake_fetch)
    r = client.post("/api/report?format=docx", data={"scheme_codes": "111"},
                    content_type="multipart/form-data")
    assert r.status_code == 200 and r.data[:2] == b"PK"
    assert r.headers["X-Run-Id"].isdigit()


def test_invalid_scheme_code_is_400(client):
    r = client.post("/api/metrics", data={"scheme_codes": "abc"},
                    content_type="multipart/form-data")
    assert r.status_code == 400


def test_upstream_failure_is_502(client, monkeypatch):
    def boom(codes, session=None):
        raise ExternalAPIError("Could not reach MFapi.in: timeout")
    monkeypatch.setattr("app.api.fetch_funds", boom)
    r = client.post("/api/metrics", data={"scheme_codes": "111"},
                    content_type="multipart/form-data")
    assert r.status_code == 502 and "MFapi.in" in r.get_json()["error"]


def test_file_takes_priority_over_scheme_codes(client, sample_csv_bytes, monkeypatch):
    def must_not_be_called(*a, **k):
        raise AssertionError("fetch_funds should not run when a file is uploaded")
    monkeypatch.setattr("app.api.fetch_funds", must_not_be_called)
    r = client.post("/api/metrics", data=upload(sample_csv_bytes, scheme_codes="111"),
                    content_type="multipart/form-data")
    assert r.status_code == 200 and len(r.get_json()["metrics"]) == 4


def test_runs_are_stored_and_retrievable(client, sample_csv_bytes):
    first = client.post("/api/metrics", data=upload(sample_csv_bytes, risk_free_pct="6.5"),
                        content_type="multipart/form-data").get_json()
    client.post("/api/report?format=pptx", data=upload(sample_csv_bytes),
                content_type="multipart/form-data")

    runs = client.get("/api/runs").get_json()["runs"]
    assert len(runs) == 2 and runs[0]["id"] > runs[1]["id"]
    assert runs[1]["source"] == "csv" and runs[1]["funds"] == 4

    detail = client.get(f"/api/runs/{first['run_id']}").get_json()
    assert detail["risk_free_pct"] == 6.5 and len(detail["metrics"]) == 4


def test_unknown_run_is_404_and_bad_limit_is_400(client):
    assert client.get("/api/runs/999").status_code == 404
    assert client.get("/api/runs?limit=abc").status_code == 400
