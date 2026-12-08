"""Flask REST API + static React front end."""
from __future__ import annotations

import io
import logging
import math
import os
from pathlib import Path

import pandas as pd
from flask import Flask, jsonify, request, send_file, send_from_directory
from sqlalchemy.exc import SQLAlchemyError

from . import db
from .charts import growth_chart
from .data import DataError, clean_nav_data, load_csv
from .external import ExternalAPIError, fetch_funds, parse_scheme_codes
from .metrics import compute_metrics
from .reports import build_pptx_report, build_word_report

log = logging.getLogger(__name__)

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
DEFAULT_DB = Path(__file__).resolve().parents[1] / "instance" / "fund_reports.db"


def _json_safe(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> list of dicts with NaN replaced by None (valid JSON)."""
    out = []
    for rec in df.to_dict(orient="records"):
        out.append({k: (None if isinstance(v, float) and math.isnan(v) else v)
                    for k, v in rec.items()})
    return out


def _process_request() -> dict:
    """Shared by every endpoint.

    Input is EITHER an uploaded CSV ('file') OR MFapi.in scheme codes
    ('scheme_codes', comma separated). A file wins if both are sent.
    """
    try:
        rf_pct = float(request.form.get("risk_free_pct", "0") or 0)
    except ValueError:
        raise DataError("risk_free_pct must be a number, e.g. 6.5")
    benchmark = (request.form.get("benchmark") or "").strip() or None

    file = request.files.get("file")
    codes_raw = (request.form.get("scheme_codes") or "").strip()
    names: dict[str, str] = {}

    if file is not None and file.filename:
        source, label = "csv", file.filename
        raw = load_csv(file.stream)
    elif codes_raw:
        codes = parse_scheme_codes(codes_raw)
        source, label = "mfapi", ",".join(codes)
        raw, names = fetch_funds(codes)
    else:
        raise DataError("Upload a CSV file in the 'file' field, or send 'scheme_codes'.")

    clean, issues = clean_nav_data(raw)
    if benchmark in names:                       # allow the benchmark to be a scheme code
        benchmark = names[benchmark]
    try:
        metrics = compute_metrics(clean, risk_free=rf_pct / 100, benchmark=benchmark)
    except ValueError as exc:
        raise DataError(str(exc))
    return {"clean": clean, "issues": issues, "metrics": metrics, "source": source,
            "label": label, "rf_pct": rf_pct, "benchmark": benchmark}


def create_app(database_url: str | None = None) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload limit

    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{DEFAULT_DB}"
    engine = db.make_engine(url)
    db.init_db(engine)
    app.extensions["engine"] = engine

    def record(result: dict):
        """Save the run; a storage failure must not break report generation."""
        try:
            return db.save_run(
                engine, source=result["source"], label=result["label"],
                risk_free_pct=result["rf_pct"], benchmark=result["benchmark"],
                issues=result["issues"], metrics=result["metrics"])
        except SQLAlchemyError:
            log.exception("Could not save run")
            return None

    @app.errorhandler(DataError)
    def handle_data_error(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(ExternalAPIError)
    def handle_external_error(err):
        return jsonify(error=str(err)), 502

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="File too large (max 5 MB)."), 413

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.post("/api/metrics")
    def metrics_endpoint():
        res = _process_request()
        run_id = record(res)
        return jsonify(run_id=run_id, metrics=_json_safe(res["metrics"]),
                       data_quality_notes=res["issues"])

    @app.post("/api/report")
    def report_endpoint():
        fmt = request.args.get("format", "docx").lower()
        if fmt not in ("docx", "pptx"):
            raise DataError("format must be 'docx' or 'pptx'.")
        res = _process_request()
        run_id = record(res)
        chart = growth_chart(res["clean"])
        if fmt == "docx":
            data, mime = build_word_report(res["metrics"], res["issues"], chart), DOCX_MIME
        else:
            data, mime = build_pptx_report(res["metrics"], res["issues"], chart), PPTX_MIME
        resp = send_file(io.BytesIO(data), mimetype=mime, as_attachment=True,
                         download_name=f"fund_performance_report.{fmt}")
        if run_id is not None:
            resp.headers["X-Run-Id"] = str(run_id)
        return resp

    @app.get("/api/runs")
    def runs_endpoint():
        try:
            limit = min(max(int(request.args.get("limit", 20)), 1), 100)
        except ValueError:
            raise DataError("limit must be an integer.")
        return jsonify(runs=db.list_runs(engine, limit))

    @app.get("/api/runs/<int:run_id>")
    def run_detail(run_id: int):
        run = db.get_run(engine, run_id)
        if run is None:
            return jsonify(error=f"Run {run_id} not found."), 404
        return jsonify(run)

    return app


if __name__ == "__main__":  # python -m app.api
    create_app().run(debug=os.environ.get("FLASK_DEBUG") == "1")
