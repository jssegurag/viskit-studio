"""GET /api/queue/active — snapshot del estado del orchestrator in-process.

Lee ``app.state.kit_event_bus`` (un :class:`KitEventBus`) y expone una lista
de kits que se están generando actualmente. El bus es una superficie
delgada in-process; inferimos "active" inspeccionando qué kit_ids tienen una
cola abierta. Cada entrada lleva una lista de progresión de 5 etapas
(preflight → enqueued → in_progress → color_locked → done) para que el
componente QueueRow del Dashboard pueda renderizar una UI tipo stepper.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/queue", tags=["queue"])


# ---------------------------------------------------------------------------
# Modelos de respuesta
# ---------------------------------------------------------------------------


StageStatus = Literal["done", "active", "queued"]


class QueueJob(BaseModel):
    kit_id: str
    sku: str | None
    name: str | None
    locale: str | None
    stages: list[StageStatus]
    current_stage: str
    eta_ms: int


class QueueActiveResponse(BaseModel):
    jobs: list[QueueJob]


# ---------------------------------------------------------------------------
# Ruta
# ---------------------------------------------------------------------------


# Progresión de etapas por defecto — cinco etapas alineadas con la secuencia
# de publicación del orchestrator (ver services.imagegen.orchestrator).
_STAGE_ORDER: tuple[str, ...] = (
    "preflight",
    "enqueued",
    "in_progress",
    "color_locked",
    "done",
)


def _snapshot_bus(bus: object | None) -> list[QueueJob]:
    """Snapshot best-effort de los kit_ids actualmente activos en el event bus.

    El bus mantiene un dict interno ``_queues`` indexado por ``kit_id``; lo
    leemos bajo el lock del bus cuando está disponible, y si no, caemos a
    una lista vacía. Esto es deliberadamente conservador: cualquier cambio
    futuro del bus que elimine ``_queues`` simplemente retornará una franja
    de queue vacía en lugar de crashear el dashboard.
    """
    if bus is None:
        return []
    queues = getattr(bus, "_queues", None)
    lock = getattr(bus, "_lock", None)
    if queues is None:
        return []
    if lock is not None:
        with lock:
            kit_ids = list(queues.keys())
    else:
        kit_ids = list(queues.keys())

    jobs: list[QueueJob] = []
    for kit_id in kit_ids:
        jobs.append(
            QueueJob(
                kit_id=str(kit_id),
                sku=None,
                name=None,
                locale=None,
                # Todas las etapas marcadas como active por defecto — el kit
                # está vivo en el bus pero no tenemos estado por imagen sin
                # parsear los eventos históricos. El frontend lo trata como
                # "en progreso".
                stages=["active"] * len(_STAGE_ORDER),
                current_stage="in_progress",
                eta_ms=0,
            )
        )
    return jobs


@router.get("/active", response_model=list[QueueJob])
def get_active_queue(req: Request) -> list[QueueJob]:
    """Retorna el snapshot de kits activos. Lista vacía cuando está ocioso."""
    bus = getattr(req.app.state, "kit_event_bus", None)
    return _snapshot_bus(bus)
