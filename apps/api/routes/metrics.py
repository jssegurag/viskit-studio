"""GET /api/metrics/weekly — agregaciones para la franja de KPIs del Dashboard.

Agrega EN VIVO desde las tablas ``marketing_kits`` + ``cost_events`` (sin un
caché ``weekly_metrics`` aparte). Retorna el bucket de la semana ISO actual
(Lun-Dom) junto con arreglos sparkline de 12 semanas para kits/compliance/cost.

``avg_manual_edit_min`` es NULL en v1 — todavía no hay superficie de
seguimiento del tiempo de edición.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from apps.api.lib.db import get_session

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


# ---------------------------------------------------------------------------
# Modelos de respuesta
# ---------------------------------------------------------------------------


class Sparks(BaseModel):
    kits: list[int]
    compliance: list[float]
    cost: list[float]


class WeeklyMetricsResponse(BaseModel):
    kits_this_week: int
    avg_compliance: float | None
    avg_manual_edit_min: float | None
    api_spend_usd_mtd: float
    sparks: Sparks


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _iso_week_start(today: date) -> date:
    """Retorna el lunes de la semana ISO de *today* (Lun=0)."""
    return today - timedelta(days=today.weekday())


def _month_start(today: date) -> date:
    return today.replace(day=1)


def _twelve_week_starts(today: date) -> list[date]:
    """Retorna el lunes de cada una de las últimas 12 semanas ISO (más antiguas primero)."""
    this_monday = _iso_week_start(today)
    return [this_monday - timedelta(weeks=11 - i) for i in range(12)]


def _row_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        normalized = value.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(normalized).date()
        except ValueError:
            try:
                return date.fromisoformat(value[:10])
            except ValueError:
                return None
    return None


# ---------------------------------------------------------------------------
# Ruta
# ---------------------------------------------------------------------------


@router.get("/weekly", response_model=WeeklyMetricsResponse)
def get_weekly_metrics(
    session: Annotated[Session, Depends(get_session)],
) -> WeeklyMetricsResponse:
    """Agrega métricas en vivo — kits de la semana ISO actual + sparklines de 12 semanas."""
    today = datetime.now(UTC).date()
    week_start = _iso_week_start(today)
    week_end_exclusive = week_start + timedelta(days=7)
    month_start = _month_start(today)
    starts = _twelve_week_starts(today)
    window_start = starts[0]
    window_end_exclusive = starts[-1] + timedelta(days=7)

    # Conteo de kits de la semana actual
    kits_this_week_row = session.execute(
        text(
            "SELECT COUNT(*) FROM marketing_kits"
            " WHERE created_at >= :start AND created_at < :end"
        ),
        {"start": week_start, "end": week_end_exclusive},
    ).scalar()
    kits_this_week = int(kits_this_week_row or 0)

    # Promedio de compliance de la semana actual. Los kits generados persisten
    # el score canónico en marketing_kits; las tablas legadas de copywriting
    # pueden estar ausentes para kits de solo imágenes.
    avg_compliance_row = session.execute(
        text(
            "SELECT AVG(score) FROM marketing_kits"
            " WHERE created_at >= :start AND created_at < :end"
            " AND score IS NOT NULL"
        ),
        {"start": week_start, "end": week_end_exclusive},
    ).scalar()
    avg_compliance = (
        float(avg_compliance_row) if avg_compliance_row is not None else None
    )

    # Gasto API mes-a-fecha
    spend_row = session.execute(
        text(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM cost_events"
            " WHERE ts >= :start AND ts < :end"
        ),
        {"start": month_start, "end": today + timedelta(days=1)},
    ).scalar()
    api_spend_usd_mtd = float(spend_row or 0.0)

    # Sparks de 12 semanas — recolecta filas con SQL portable y luego agrupa
    # en Python para que tanto PostgreSQL como SQLite eviten date_trunc/casts
    # ::dependientes del dialecto.
    kit_rows = session.execute(
        text(
            "SELECT created_at"
            " FROM marketing_kits"
            " WHERE created_at >= :start AND created_at < :end"
        ),
        {"start": window_start, "end": window_end_exclusive},
    ).all()
    kit_map: dict[date, int] = {}
    for row in kit_rows:
        row_day = _row_date(row.created_at)
        if row_day is None:
            continue
        wk = _iso_week_start(row_day)
        kit_map[wk] = kit_map.get(wk, 0) + 1
    sparks_kits = [kit_map.get(s, 0) for s in starts]

    comp_rows = session.execute(
        text(
            "SELECT created_at, score"
            " FROM marketing_kits"
            " WHERE created_at >= :start AND created_at < :end"
            " AND score IS NOT NULL"
        ),
        {"start": window_start, "end": window_end_exclusive},
    ).all()
    comp_values: dict[date, list[float]] = {}
    for row in comp_rows:
        if row.score is None:
            continue
        row_day = _row_date(row.created_at)
        if row_day is None:
            continue
        wk = _iso_week_start(row_day)
        comp_values.setdefault(wk, []).append(float(row.score))
    comp_map = {
        wk: sum(values) / len(values)
        for wk, values in comp_values.items()
        if values
    }
    sparks_compliance = [comp_map.get(s, 0.0) for s in starts]

    cost_rows = session.execute(
        text(
            "SELECT ts, cost_usd"
            " FROM cost_events"
            " WHERE ts >= :start AND ts < :end"
        ),
        {"start": window_start, "end": window_end_exclusive},
    ).all()
    cost_map: dict[date, float] = {}
    for row in cost_rows:
        if row.cost_usd is None:
            continue
        row_day = _row_date(row.ts)
        if row_day is None:
            continue
        wk = _iso_week_start(row_day)
        cost_map[wk] = cost_map.get(wk, 0.0) + float(row.cost_usd)
    sparks_cost = [cost_map.get(s, 0.0) for s in starts]

    return WeeklyMetricsResponse(
        kits_this_week=kits_this_week,
        avg_compliance=avg_compliance,
        avg_manual_edit_min=None,
        api_spend_usd_mtd=api_spend_usd_mtd,
        sparks=Sparks(
            kits=sparks_kits,
            compliance=sparks_compliance,
            cost=sparks_cost,
        ),
    )
