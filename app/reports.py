"""Programmatic generation of client deliverables (Word and PowerPoint)."""
from __future__ import annotations

import io

import pandas as pd
from docx import Document
from docx.shared import Inches, Pt as DPt
from pptx import Presentation
from pptx.util import Inches as PInches
from pptx.util import Pt


def _pct(x) -> str:
    return "-" if x is None or pd.isna(x) else f"{x * 100:.2f}%"


def _num(x) -> str:
    return "-" if x is None or pd.isna(x) else f"{x:.2f}"


def table_rows(metrics: pd.DataFrame) -> tuple[list[str], list[list[str]]]:
    """Formatted header + rows shared by the Word and PowerPoint reports."""
    header = ["Fund", "Total return", "CAGR", "Volatility", "Sharpe", "Max drawdown"]
    has_excess = "excess_return" in metrics.columns
    if has_excess:
        header.append("vs benchmark")
    rows = []
    for _, r in metrics.iterrows():
        row = [r["fund"], _pct(r["total_return"]), _pct(r["cagr"]),
               _pct(r["volatility"]), _num(r["sharpe"]), _pct(r["max_drawdown"])]
        if has_excess:
            row.append(_pct(r["excess_return"]))
        rows.append(row)
    return header, rows


def _period(metrics: pd.DataFrame) -> str:
    return f"{metrics['start'].min()} to {metrics['end'].max()}"


def build_word_report(metrics: pd.DataFrame, issues: list[str], chart_png: bytes) -> bytes:
    doc = Document()
    doc.add_heading("Fund Performance Report", level=0)
    doc.add_paragraph(f"Reporting period: {_period(metrics)}")
    doc.add_paragraph(
        "Figures are calculated from monthly NAV data. Volatility and Sharpe "
        "ratio are annualised; returns are not net of fees unless the NAV is."
    )

    doc.add_heading("Performance summary", level=1)
    header, rows = table_rows(metrics)
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Light Grid Accent 1"
    table.autofit = False
    for i, h in enumerate(header):
        table.rows[0].cells[i].text = h
    for row in rows:
        cells = table.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = v
    other = (6.5 - 1.5) / (len(header) - 1)          # first column wider for fund names
    for r in table.rows:
        for i, cell in enumerate(r.cells):
            cell.width = Inches(1.5 if i == 0 else other)
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.size = DPt(9)

    doc.add_heading("Growth of 100", level=1)
    doc.add_picture(io.BytesIO(chart_png), width=Inches(6))

    doc.add_heading("Data quality notes", level=1)
    if issues:
        for issue in issues:
            doc.add_paragraph(issue, style="List Bullet")
    else:
        doc.add_paragraph("No data quality issues found.")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_pptx_report(metrics: pd.DataFrame, issues: list[str], chart_png: bytes) -> bytes:
    prs = Presentation()

    # 1. title slide
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "Fund Performance Report"
    s.placeholders[1].text = f"Reporting period: {_period(metrics)}"

    # 2. metrics table
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Performance summary"
    header, rows = table_rows(metrics)
    shape = s.shapes.add_table(len(rows) + 1, len(header), PInches(0.4), PInches(1.8),
                               PInches(9.2), PInches(0.5) * (len(rows) + 1))
    tbl = shape.table
    for j, h in enumerate(header):
        tbl.cell(0, j).text = h
    for i, row in enumerate(rows, start=1):
        for j, v in enumerate(row):
            tbl.cell(i, j).text = v
    for r in tbl.rows:
        for c in r.cells:
            for p in c.text_frame.paragraphs:
                p.font.size = Pt(12)

    # 3. chart
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Growth of 100"
    s.shapes.add_picture(io.BytesIO(chart_png), PInches(0.9), PInches(1.8), width=PInches(8.2))

    # 4. data quality
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Data quality notes"
    box = s.shapes.add_textbox(PInches(0.7), PInches(1.8), PInches(8.6), PInches(4.5))
    tf = box.text_frame
    tf.word_wrap = True
    for k, issue in enumerate(issues or ["No data quality issues found."]):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        p.text = ("- " if issues else "") + issue
        p.font.size = Pt(16)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
