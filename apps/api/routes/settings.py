"""Ruta de Settings — POST /api/settings estructurado con read-modify-write interno.

EPIC-8: expone las 4 opciones a nivel de workspace (``brand_color``,
``default_locale``, ``monthly_cap_usd``, ``export_preset``) sobre un sobre
JSON tipado para que el frontend se mantenga simple (sin superficie de
checksum).

Internamente, la ruta hace su propio read → merge → write vía
:mod:`apps.api.lib.config_io`, con un retry acotado en
``ConfigChecksumMismatchError`` / ``ConfigInodeChangedError`` para que una
escritura concurrente de provider-endpoints no pueda causar 409s espurios
para el formulario simple de Settings.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from apps.api.lib import config_io
from apps.api.lib.config_io import (
    ConfigChecksumMismatchError,
    ConfigInodeChangedError,
    ConfigLockTimeoutError,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MAX_CHECKSUM_RETRIES = 3


# ---------------------------------------------------------------------------
# Modelos de request / response
# ---------------------------------------------------------------------------


class SettingsUpdate(BaseModel):
    """Los cuatro campos son opcionales — solo se mergean las claves provistas."""

    brand_color: str | None = None
    default_locale: Literal["zh", "en", "es"] | None = None
    monthly_cap_usd: float | None = Field(default=None, ge=0)
    export_preset: str | None = None

    @field_validator("brand_color")
    @classmethod
    def _validate_brand_color(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not _HEX_COLOR_RE.match(v):
            raise ValueError("brand_color must match ^#[0-9A-Fa-f]{6}$")
        return v

    @field_validator("export_preset")
    @classmethod
    def _validate_export_preset(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not v.strip():
            raise ValueError("export_preset must be non-empty if provided")
        return v


class SettingsResponse(BaseModel):
    """Snapshot post-escritura de los 4 campos a nivel de workspace."""

    brand_color: str | None
    default_locale: str | None
    monthly_cap_usd: float | None
    export_preset: str | None


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _config_path() -> Path:
    """Resuelve la ruta de configuración activa en tiempo de request.

    El default coincide con ``apps.api.main`` para que las rutas
    lean/escriban el mismo archivo desde el que arrancó el registry.
    ``config.yaml.example`` es documentación de solo lectura y nunca debe
    ser mutada por handlers de request.
    """
    return Path(os.environ.get("CONFIG_PATH", "data/config.yaml"))


def _parse_yaml(content: str) -> dict[str, Any]:
    data = yaml.safe_load(content) or {}
    if not isinstance(data, dict):
        return {}
    return data


def _merged_fields(update: SettingsUpdate) -> dict[str, Any]:
    """Retorna el subconjunto de campos de update que fueron provistos (no-None)."""
    return {
        key: value
        for key, value in update.model_dump(exclude_none=True).items()
    }


# ---------------------------------------------------------------------------
# POST /api/settings
# ---------------------------------------------------------------------------


@router.post("", response_model=SettingsResponse)
def post_settings(payload: SettingsUpdate) -> SettingsResponse:
    """Read-modify-write de las 4 opciones a nivel de workspace en config.yaml.

    Reintenta hasta ``_MAX_CHECKSUM_RETRIES`` veces si la config se desfasó
    por debajo (escritura concurrente de provider). Inode-changed se trata
    igual que checksum-mismatch.
    """
    path = _config_path()
    overrides = _merged_fields(payload)

    last_data: dict[str, Any] | None = None

    for attempt in range(_MAX_CHECKSUM_RETRIES):
        content, expected_sha = config_io.read(path)
        data = _parse_yaml(content)
        for key, value in overrides.items():
            data[key] = value
        new_content = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
        try:
            config_io.write(path, expected_sha, new_content)
        except ConfigLockTimeoutError as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": exc.error_code, "retry_after_s": exc.retry_after},
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc
        except (ConfigChecksumMismatchError, ConfigInodeChangedError):
            if attempt == _MAX_CHECKSUM_RETRIES - 1:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "CHECKSUM_MISMATCH"},
                ) from None
            continue
        last_data = data
        break

    # ``last_data`` siempre queda poblado en el camino exitoso (el loop lo
    # setea justo antes del break). Cae a una relectura si no — esto nunca
    # debería pasar dado el contrato de retry anterior.
    if last_data is None:
        content, _ = config_io.read(path)
        last_data = _parse_yaml(content)

    monthly_cap_raw = last_data.get("monthly_cap_usd")
    try:
        monthly_cap: float | None = (
            float(monthly_cap_raw) if monthly_cap_raw is not None else None
        )
    except (TypeError, ValueError):
        monthly_cap = None

    def _opt_str(key: str) -> str | None:
        value = last_data.get(key) if last_data else None
        if value is None:
            return None
        return str(value)

    return SettingsResponse(
        brand_color=_opt_str("brand_color"),
        default_locale=_opt_str("default_locale"),
        monthly_cap_usd=monthly_cap,
        export_preset=_opt_str("export_preset"),
    )


__all__ = ["router", "SettingsUpdate", "SettingsResponse"]
