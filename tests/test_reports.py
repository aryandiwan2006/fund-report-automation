import io

from docx import Document
from pptx import Presentation

from app.charts import growth_chart
from app.data import clean_nav_data, load_csv
from app.metrics import compute_metrics
from app.reports import build_pptx_report, build_word_report, table_rows


def _inputs(csv_bytes):
    clean, issues = clean_nav_data(load_csv(io.BytesIO(csv_bytes)))
    metrics = compute_metrics(clean, risk_free=0.05, benchmark="Benchmark Index")
    return clean, issues, metrics


def test_chart_is_a_png(sample_csv_bytes):
    clean, _, _ = _inputs(sample_csv_bytes)
    assert growth_chart(clean)[:8] == b"\x89PNG\r\n\x1a\n"


def test_table_rows_shape(sample_csv_bytes):
    _, _, metrics = _inputs(sample_csv_bytes)
    header, rows = table_rows(metrics)
    assert header[-1] == "vs benchmark"
    assert len(rows) == 4 and all(len(r) == len(header) for r in rows)


def test_word_report_opens_and_has_content(sample_csv_bytes):
    clean, issues, metrics = _inputs(sample_csv_bytes)
    data = build_word_report(metrics, issues, growth_chart(clean))
    doc = Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Fund Performance Report" in text
    assert len(doc.tables) == 1
    assert len(doc.tables[0].rows) == 1 + 4          # header + 4 funds
    assert len(doc.inline_shapes) == 1               # the chart


def test_pptx_report_opens_and_has_four_slides(messy_csv_bytes):
    clean, issues, metrics = _inputs(messy_csv_bytes)
    assert issues                                    # messy file must report problems
    prs = Presentation(io.BytesIO(build_pptx_report(metrics, issues, growth_chart(clean))))
    assert len(prs.slides) == 4
