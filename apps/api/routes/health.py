"""GET /health — health check de runtime solo sobre la base de datos."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from apps.api.lib.db import database_backend, ping_database

router = APIRouter()

_TIMEOUT = 2.0


@router.get("/health")
async def health() -> JSONResponse:
    """Sondea la base de datos configurada con un timeout de 2s."""
    database_status = await ping_database(_TIMEOUT)
    overall = "ok" if database_status == "connected" else "degraded"

    return JSONResponse(
        content={
            "status": overall,
            "database": database_status,
            "database_backend": database_backend(),
            # Clave retrocompatible para bundles web antiguos.
            "postgres": database_status,
        }
    )
