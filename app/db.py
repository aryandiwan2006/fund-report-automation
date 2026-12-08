"""Persistence with SQLAlchemy 2.0 (SQLite by default).

Schema (one-to-many):

    runs (id PK, created_at, source, label, risk_free_pct, benchmark, notes_json)
      |
      +--< fund_metrics (id PK, run_id FK -> runs.id, fund, start, end, months,
                         total_return, cagr, volatility, sharpe, max_drawdown,
                         best_month, worst_month, excess_return)

Each calculation is stored as one run with one metrics row per fund.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    source: Mapped[str] = mapped_column(String(20))          # "csv" or "mfapi"
    label: Mapped[str] = mapped_column(String(200))          # file name or scheme codes
    risk_free_pct: Mapped[float] = mapped_column(Float, default=0.0)
    benchmark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes_json: Mapped[str] = mapped_column(Text, default="[]")

    metrics: Mapped[list["FundMetric"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="FundMetric.id"
    )


class FundMetric(Base):
    __tablename__ = "fund_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    fund: Mapped[str] = mapped_column(String(200))
    start: Mapped[str] = mapped_column(String(10))
    end: Mapped[str] = mapped_column(String(10))
    months: Mapped[int] = mapped_column(Integer)
    total_return: Mapped[float] = mapped_column(Float)
    cagr: Mapped[float] = mapped_column(Float)
    volatility: Mapped[float | None] = mapped_column(Float, nullable=True)
    sharpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_drawdown: Mapped[float] = mapped_column(Float)
    best_month: Mapped[float] = mapped_column(Float)
    worst_month: Mapped[float] = mapped_column(Float)
    excess_return: Mapped[float | None] = mapped_column(Float, nullable=True)

    run: Mapped[Run] = relationship(back_populates="metrics")


def make_engine(url: str) -> Engine:
    """Create an engine. In-memory SQLite needs a single shared connection."""
    if url.startswith("sqlite") and url in ("sqlite://", "sqlite:///:memory:"):
        return create_engine(url, poolclass=StaticPool,
                             connect_args={"check_same_thread": False})
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url)


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def _clean(value):
    """NaN / numpy numbers -> plain Python values the DB driver accepts."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
        if isinstance(value, float) and math.isnan(value):
            return None
    return value


def save_run(engine: Engine, *, source: str, label: str, risk_free_pct: float,
             benchmark: str | None, issues: list[str], metrics: pd.DataFrame) -> int:
    with Session(engine) as session:
        run = Run(source=source, label=label[:200], risk_free_pct=risk_free_pct,
                  benchmark=benchmark, notes_json=json.dumps(issues))
        for rec in metrics.to_dict(orient="records"):
            run.metrics.append(FundMetric(
                fund=rec["fund"], start=rec["start"], end=rec["end"],
                months=int(rec["months"]),
                total_return=_clean(rec["total_return"]), cagr=_clean(rec["cagr"]),
                volatility=_clean(rec["volatility"]), sharpe=_clean(rec["sharpe"]),
                max_drawdown=_clean(rec["max_drawdown"]),
                best_month=_clean(rec["best_month"]), worst_month=_clean(rec["worst_month"]),
                excess_return=_clean(rec.get("excess_return")),
            ))
        session.add(run)
        session.commit()
        return run.id


def _run_summary(run: Run) -> dict:
    return {
        "id": run.id,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "source": run.source,
        "label": run.label,
        "risk_free_pct": run.risk_free_pct,
        "benchmark": run.benchmark,
        "funds": len(run.metrics),
    }


def list_runs(engine: Engine, limit: int = 20) -> list[dict]:
    with Session(engine) as session:
        runs = session.scalars(select(Run).order_by(Run.id.desc()).limit(limit)).all()
        return [_run_summary(r) for r in runs]


def get_run(engine: Engine, run_id: int) -> dict | None:
    with Session(engine) as session:
        run = session.get(Run, run_id)
        if run is None:
            return None
        out = _run_summary(run)
        out["data_quality_notes"] = json.loads(run.notes_json)
        out["metrics"] = [
            {c.name: getattr(m, c.name) for c in FundMetric.__table__.columns
             if c.name not in ("id", "run_id")}
            for m in run.metrics
        ]
        return out
