"""Rutas de gestión de providers — endpoints, salud, resumen.

* ``POST /api/providers/endpoints/{role}`` crea un rol de provider estructurado.
* ``GET /api/providers/health`` toma una snapshot del estado de bindings del
  registry actual.
* ``GET /api/providers/summary`` resume el ``config.yaml`` en disco.

Las tres rutas resuelven la ruta de config en tiempo de request vía la
variable de entorno ``CONFIG_PATH`` (por defecto ``data/config.yaml``,
coincidiendo con el path de arranque en ``apps.api.main``) para que los tests
puedan monkeypatchearla sin reimportar.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from apps.api.lib import config_io, secrets_store
from apps.api.lib.config_io import (
    ConfigChecksumMismatchError,
    ConfigInodeChangedError,
    ConfigLockTimeoutError,
)
from services.providers.anthropic_compatible import AnthropicCompatibleAdapter
from services.providers.image_generation import UniversalImageGenerationAdapter
from services.providers.openai_compatible import OpenAICompatibleAdapter
from services.providers.registry import REQUIRED_ROLES, ProviderConfigError
from services.providers.registry import boot as boot_registry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/providers", tags=["providers"])
ProviderProtocol = Literal["openai_compatible", "anthropic_compatible", "image_generation"]


# ---------------------------------------------------------------------------
# Modelos de request / response
# ---------------------------------------------------------------------------


class SaveEndpointsRequest(BaseModel):
    new_yaml: str
    expected_sha256: str


class SaveEndpointsResponse(BaseModel):
    new_sha256: str
    registry_rebooted: bool = True
    warning: str | None = None


def _reboot_or_warn(req: Request, path: Path) -> tuple[bool, str | None]:
    """Intenta re-arrancar el registry desde *path*; ante fallo deja el
    registry anterior en su lugar y retorna una cadena de warning que la ruta
    puede exponer en la respuesta para que la UI la muestre como toast.
    """
    try:
        req.app.state.registry = boot_registry(path)
    except ProviderConfigError as exc:
        logger.warning("registry reboot failed: %s", exc)
        return False, str(exc)
    return True, None


HealthStatus = Literal["ok", "warn", "error"]


class ProviderHealthRow(BaseModel):
    endpoint_id: str
    role: str
    base_url: str | None
    status: HealthStatus | None
    latency_ms: int | None
    last_check: str | None
    unbound: list[str] | None = None


class ProvidersSummaryResponse(BaseModel):
    endpoints_count: int
    monthly_cap_usd: float | None
    brand_color: str | None
    default_locale: str | None
    export_preset: str | None


class EndpointStanza(BaseModel):
    protocol: str
    base_url: str
    api_key_env: str
    model: str
    adapter: str | None = None


class EndpointSecretResponse(BaseModel):
    api_key: str


class CreateEndpointRequest(BaseModel):
    protocol: ProviderProtocol
    base_url: str
    model: str
    name: str
    api_key: str
    adapter: str | None = None


class UpdateEndpointRequest(BaseModel):
    protocol: ProviderProtocol
    base_url: str
    model: str
    name: str
    # Cuando es no-vacío, el secreto se re-guarda y se deriva un nuevo nombre
    # de variable de entorno. Cuando está vacío/omitido, se preserva el
    # api_key_env existente en disco para que el operador pueda editar
    # URL/modelo sin tener que volver a pegar claves.
    api_key: str | None = None
    adapter: str | None = None


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _config_path() -> Path:
    """Resuelve la ruta de configuración activa en tiempo de request.

    El default coincide con ``apps.api.main`` para que las rutas escriban en
    el mismo archivo desde el que arrancó el registry. ``config.yaml.example``
    es documentación de solo lectura y nunca debe ser mutada por handlers de
    request.
    """
    return Path(os.environ.get("CONFIG_PATH", "data/config.yaml"))


def _load_config_dict(path: Path) -> dict[str, Any]:
    content, _ = config_io.read(path)
    data = yaml.safe_load(content) or {}
    if not isinstance(data, dict):
        return {}
    return data


def _normalise_base_url_for_storage(
    protocol: ProviderProtocol, base_url: str, adapter: str | None = None
) -> str:
    """Guarda raíces del provider; los adapters agregan segmentos de versión de API al path."""
    base = base_url.strip().rstrip("/")
    lower = base.lower()
    if protocol in {"openai_compatible", "anthropic_compatible"} and lower.endswith("/v1"):
        return base[:-3]
    if protocol == "image_generation":
        if adapter == "gemini" and lower.endswith("/v1beta"):
            return base[:-7]
        if adapter == "volcengine_ark":
            for suffix in ("/api/v3/images/generations", "/api/v3"):
                if lower.endswith(suffix):
                    return base[: -len(suffix)]
        if adapter != "gemini" and lower.endswith("/v1"):
            return base[:-3]
    return base


def _ensure_role_protocol_allowed(role: str, protocol: ProviderProtocol) -> None:
    if role == "image":
        if protocol == "anthropic_compatible":
            raise HTTPException(
                status_code=400,
                detail="image role supports image_generation or openai_compatible",
            )
        return
    if role in {"vision", "llm", "compliance_screen"} and protocol == "image_generation":
        raise HTTPException(
            status_code=400,
            detail="image_generation can only be used by the image role",
        )


# ---------------------------------------------------------------------------
# POST /api/providers/endpoints
# ---------------------------------------------------------------------------


@router.post("/endpoints", response_model=SaveEndpointsResponse)
def save_endpoints(payload: SaveEndpointsRequest, req: Request) -> SaveEndpointsResponse:
    """Guarda el nuevo cuerpo YAML de configuración. Semántica ADR-010 v2 de lock+checksum."""
    path = _config_path()
    try:
        new_sha, _status = config_io.write(
            path, payload.expected_sha256, payload.new_yaml
        )
    except ConfigLockTimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": exc.error_code, "retry_after_s": exc.retry_after},
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except ConfigChecksumMismatchError as exc:
        current_yaml, current_sha = config_io.read(path)
        raise HTTPException(
            status_code=409,
            detail={
                "code": exc.error_code,
                "current_yaml": current_yaml,
                "current_sha256": current_sha,
            },
        ) from exc
    except ConfigInodeChangedError as exc:
        current_yaml, _ = config_io.read(path)
        raise HTTPException(
            status_code=409,
            detail={"code": exc.error_code, "current_yaml": current_yaml},
        ) from exc
    # Re-arranca el registry desde el nuevo YAML para que /health y el Sankey
    # reflejen el cambio sin reiniciar el servidor. Si el nuevo YAML está
    # malformado o le falta un rol requerido, deja en su lugar el registry
    # anterior y expone el warning para que la UI lo muestre como toast.
    rebooted, warning = _reboot_or_warn(req, path)
    return SaveEndpointsResponse(
        new_sha256=new_sha, registry_rebooted=rebooted, warning=warning
    )


# ---------------------------------------------------------------------------
# GET + POST + PUT /api/providers/endpoints/{role}
# ---------------------------------------------------------------------------


@router.get("/endpoints/{role}", response_model=EndpointStanza)
def get_endpoint(role: str) -> EndpointStanza:
    """Retorna la stanza estructurada para *role* para que la UI pueda prellenar el modal de edición."""
    path = _config_path()
    data = _load_config_dict(path)
    providers = data.get("providers") or {}
    stanza = providers.get(role)
    if not isinstance(stanza, dict):
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    return EndpointStanza(
        protocol=str(stanza.get("protocol", "")),
        base_url=str(stanza.get("base_url", "")),
        api_key_env=str(stanza.get("api_key_env", "")),
        model=str(stanza.get("model", "")),
        adapter=(str(stanza.get("adapter")) if stanza.get("adapter") is not None else None),
    )


@router.get("/endpoints/{role}/secret", response_model=EndpointSecretResponse)
def get_endpoint_secret(role: str) -> EndpointSecretResponse:
    """Retorna el secreto guardado localmente para *role*.

    Solo se pueden revelar las claves guardadas a través de ``data/secrets.json``.
    Si el endpoint está respaldado por una variable de entorno/shell, la UI
    todavía puede sondearlo vía ``api_key_env``, pero el valor en texto plano
    no se expone aquí.
    """
    path = _config_path()
    data = _load_config_dict(path)
    providers = data.get("providers") or {}
    stanza = providers.get(role)
    if not isinstance(stanza, dict):
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    api_key_env = str(stanza.get("api_key_env", "")).strip()
    if not api_key_env:
        raise HTTPException(status_code=404, detail="api_key_env not found")
    api_key = secrets_store.get(api_key_env)
    if api_key is None:
        raise HTTPException(status_code=404, detail="saved key not found")
    return EndpointSecretResponse(api_key=api_key)


@router.post("/endpoints/{role}", response_model=SaveEndpointsResponse)
def create_endpoint(
    role: str, payload: CreateEndpointRequest, req: Request
) -> SaveEndpointsResponse:
    """Crea la stanza de un solo rol sin exponer la edición de YAML a la UI."""
    api_key = payload.api_key.strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="api_key is required")

    path = _config_path()
    content, current_sha = config_io.read(path)
    data = yaml.safe_load(content) or {}
    if not isinstance(data, dict):
        data = {}
    providers = data.get("providers") or {}
    if not isinstance(providers, dict):
        providers = {}
    _ensure_role_protocol_allowed(role, payload.protocol)
    if role in providers:
        raise HTTPException(
            status_code=409,
            detail=f"role already exists: {role}. edit the existing role instead",
        )

    adapter = payload.adapter or "openai"
    api_key_env = secrets_store.derive_env_name(role=role, name=payload.name)
    secrets_store.put(api_key_env, api_key)
    providers[role] = {
        "protocol": payload.protocol,
        "base_url": _normalise_base_url_for_storage(
            payload.protocol, payload.base_url, adapter
        ),
        "api_key_env": api_key_env,
        "model": payload.model,
    }
    if payload.protocol == "image_generation":
        providers[role]["adapter"] = adapter
    data["providers"] = providers
    new_yaml = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    try:
        new_sha, _ = config_io.write(path, current_sha, new_yaml)
    except ConfigLockTimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": exc.error_code, "retry_after_s": exc.retry_after},
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    rebooted, warning = _reboot_or_warn(req, path)
    return SaveEndpointsResponse(
        new_sha256=new_sha, registry_rebooted=rebooted, warning=warning
    )


@router.put("/endpoints/{role}", response_model=SaveEndpointsResponse)
def update_endpoint(
    role: str, payload: UpdateEndpointRequest, req: Request
) -> SaveEndpointsResponse:
    """Reemplaza la stanza de un solo rol.

    Semántica de ``api_key``: ``None``, cadena vacía y solo espacios significan
    "preservar el binding de env-var existente en disco". Cualquier otro
    valor se persiste en el almacén de secretos y se reescribe el
    ``api_key_env`` del YAML al nombre de env derivado. Para desvincular
    explícitamente, DELETE el rol y vuelve a hacer POST.
    """
    path = _config_path()
    content, current_sha = config_io.read(path)
    data = yaml.safe_load(content) or {}
    providers = data.get("providers") or {}
    existing = providers.get(role)
    if not isinstance(existing, dict):
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    _ensure_role_protocol_allowed(role, payload.protocol)

    new_key = (payload.api_key or "").strip()
    if new_key:
        api_key_env = secrets_store.derive_env_name(role=role, name=payload.name)
        secrets_store.put(api_key_env, new_key)
    else:
        api_key_env = str(existing.get("api_key_env", ""))

    adapter = payload.adapter or str(existing.get("adapter") or "openai")
    providers[role] = {
        "protocol": payload.protocol,
        "base_url": _normalise_base_url_for_storage(
            payload.protocol, payload.base_url, adapter
        ),
        "api_key_env": api_key_env,
        "model": payload.model,
    }
    if payload.protocol == "image_generation":
        providers[role]["adapter"] = adapter
    data["providers"] = providers
    new_yaml = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    try:
        new_sha, _ = config_io.write(path, current_sha, new_yaml)
    except ConfigLockTimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": exc.error_code, "retry_after_s": exc.retry_after},
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    rebooted, warning = _reboot_or_warn(req, path)
    return SaveEndpointsResponse(
        new_sha256=new_sha, registry_rebooted=rebooted, warning=warning
    )


# ---------------------------------------------------------------------------
# DELETE /api/providers/endpoints/{role}
# ---------------------------------------------------------------------------


@router.delete("/endpoints/{role}", response_model=SaveEndpointsResponse)
def delete_endpoint(role: str, req: Request) -> SaveEndpointsResponse:
    """Quita la stanza de un rol de config.yaml y re-arranca el registry.

    Read-modify-write bajo el mismo protocolo de lock+checksum que POST. Rol
    inexistente → 404. Roles requeridos (``REQUIRED_ROLES``) → 409; borrarlos
    haría que el próximo startup crashee con ERR-PROV-001. Usa PUT para
    cambiar configuraciones.
    """
    if role in REQUIRED_ROLES:
        raise HTTPException(
            status_code=409,
            detail=f"role is required and cannot be deleted: {role}. Edit it instead.",
        )
    path = _config_path()
    content, current_sha = config_io.read(path)
    data = yaml.safe_load(content) or {}
    providers = data.get("providers") or {}
    if role not in providers:
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    del providers[role]
    data["providers"] = providers
    new_yaml = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    try:
        new_sha, _ = config_io.write(path, current_sha, new_yaml)
    except ConfigLockTimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": exc.error_code, "retry_after_s": exc.retry_after},
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    rebooted, warning = _reboot_or_warn(req, path)
    return SaveEndpointsResponse(
        new_sha256=new_sha, registry_rebooted=rebooted, warning=warning
    )


# ---------------------------------------------------------------------------
# GET /api/providers/health
# ---------------------------------------------------------------------------


_KNOWN_ROLES: tuple[str, ...] = (
    "vision",
    "llm",
    "image",
    "compliance_screen",
)


@router.get("/health", response_model=list[ProviderHealthRow])
def get_provider_health(req: Request) -> list[ProviderHealthRow]:
    """Snapshot de salud por rol derivado de ``app.state.registry``.

    Las probes de latencia aún no están implementadas (status/latency_ms en
    None). Cuando un rol conocido no tiene binding, la fila lleva el nombre
    del rol en ``unbound`` para que el frontend pueda renderizar el chip de
    warning.
    """
    registry = getattr(req.app.state, "registry", None)
    snap_providers: dict[str, Any] = {}
    if registry is not None:
        try:
            snap = registry.snapshot()
            snap_providers = snap.get("providers", {}) or {}
        except Exception:
            snap_providers = {}

    rows: list[ProviderHealthRow] = []
    for role in _KNOWN_ROLES:
        entry = snap_providers.get(role)
        if entry is None:
            rows.append(
                ProviderHealthRow(
                    endpoint_id=role,
                    role=role,
                    base_url=None,
                    status=None,
                    latency_ms=None,
                    last_check=None,
                    unbound=[role],
                )
            )
            continue
        rows.append(
            ProviderHealthRow(
                endpoint_id=str(entry.get("model") or role),
                role=role,
                base_url=str(entry.get("base_url") or "") or None,
                status=None,
                latency_ms=None,
                last_check=None,
                unbound=None,
            )
        )
    return rows


# ---------------------------------------------------------------------------
# GET /api/providers/models
# ---------------------------------------------------------------------------


class ProviderProbeRow(BaseModel):
    role: str
    ok: bool
    latency_ms: int
    models: list[str]
    error: str | None = None


class ProviderProbeResponse(BaseModel):
    rows: list[ProviderProbeRow]


class ProbeCandidateRequest(BaseModel):
    protocol: ProviderProtocol
    base_url: str
    # O bien: un nombre de variable de entorno a leer (api_key_env), o una
    # clave inline (api_key). Las claves inline se usan para probes one-shot
    # desde el modal de Add-Endpoint, para que el usuario no tenga que
    # gestionar env vars; nunca se persisten desde este endpoint.
    api_key_env: str | None = None
    api_key: str | None = None
    adapter: str | None = None


class ProbeCandidateResponse(BaseModel):
    ok: bool
    latency_ms: int
    models: list[str]
    error: str | None = None


class StoreSecretRequest(BaseModel):
    role: str
    name: str
    api_key: str


class StoreSecretResponse(BaseModel):
    api_key_env: str


class ConfigStateResponse(BaseModel):
    yaml: str
    sha256: str


@router.get("/models", response_model=ProviderProbeResponse)
def list_provider_models(
    req: Request,
    role: str | None = Query(default=None),
) -> ProviderProbeResponse:
    """Sondea los catálogos de modelos de los adapters bindeados en el registry.

    Cada adapter golpea su propio endpoint ``/models`` (OpenAI:
    ``{base_url}/models``, Anthropic: ``{base_url}/v1/models``). Pasar
    ``?role=llm`` sondea un solo rol para que la UI pueda probar una fila
    sin esperar por cada backend configurado.
    """
    roles = (role,) if role else _KNOWN_ROLES
    registry = getattr(req.app.state, "registry", None)
    rows: list[ProviderProbeRow] = []
    if registry is None:
        return ProviderProbeResponse(
            rows=[
                ProviderProbeRow(
                    role=current, ok=False, latency_ms=0, models=[], error="unbound",
                )
                for current in roles
            ]
        )

    for current in roles:
        try:
            adapter = registry.get(current)
        except Exception:
            rows.append(
                ProviderProbeRow(
                    role=current, ok=False, latency_ms=0, models=[], error="unbound",
                )
            )
            continue
        if not hasattr(adapter, "probe"):
            rows.append(
                ProviderProbeRow(
                    role=current, ok=False, latency_ms=0, models=[],
                    error="probe unsupported",
                )
            )
            continue
        result = adapter.probe()
        rows.append(
            ProviderProbeRow(
                role=current,
                ok=result.ok,
                latency_ms=result.latency_ms,
                models=result.models,
                error=result.error,
            )
        )
    return ProviderProbeResponse(rows=rows)


# ---------------------------------------------------------------------------
# POST /api/providers/probe  — probe an un-registered candidate endpoint
# ---------------------------------------------------------------------------


@router.post("/probe", response_model=ProbeCandidateResponse)
def probe_candidate(payload: ProbeCandidateRequest) -> ProbeCandidateResponse:
    """Sondea un endpoint candidato (no registrado) y retorna su catálogo de modelos.

    Acepta o bien un nombre ``api_key_env`` existente (que se lee vía
    ``os.environ``) o un ``api_key`` inline (usado directamente para el probe
    pero nunca persistido). El camino inline permite que el AddEndpointModal
    sondee una clave recién pegada antes de que el operador se comprometa a
    guardarla.

    Contrato del adapter: ``probe()`` nunca lanza — las fallas aparecen como
    ``ok=False`` con un string ``error``.
    """
    if payload.api_key is None and not payload.api_key_env:
        raise HTTPException(
            status_code=422,
            detail="provide either api_key or api_key_env",
        )

    if payload.protocol == "image_generation":
        image_adapter = UniversalImageGenerationAdapter(
            base_url=payload.base_url,
            api_key_env=payload.api_key_env or "INLINE",
            model="",
            role="probe",
            adapter=payload.adapter or "openai",
            api_key=payload.api_key,
        )
        result = image_adapter.probe()
        return ProbeCandidateResponse(
            ok=result.ok,
            latency_ms=result.latency_ms,
            models=result.models,
            error=result.error,
        )

    cls = (
        OpenAICompatibleAdapter
        if payload.protocol == "openai_compatible"
        else AnthropicCompatibleAdapter
    )
    # Pasa la clave inline directamente al adapter (sin mutar el env), para
    # que requests de probe concurrentes no puedan correrse una carrera
    # sobre un slot global del proceso compartido.
    adapter = cls(
        base_url=payload.base_url,
        api_key_env=payload.api_key_env or "INLINE",
        model="",
        role="probe",
        api_key=payload.api_key,
    )
    result = adapter.probe()
    return ProbeCandidateResponse(
        ok=result.ok,
        latency_ms=result.latency_ms,
        models=result.models,
        error=result.error,
    )


@router.post("/secrets", response_model=StoreSecretResponse)
def store_secret(payload: StoreSecretRequest) -> StoreSecretResponse:
    """Persiste una clave de API en el almacén de secretos ignorado por git y la inyecta en el env.

    Deriva un nombre de variable de entorno determinístico a partir de
    ``role`` + ``name`` para que el operador nunca tenga que inventar uno.
    La clave en texto plano vive solo en ``data/secrets.json`` (gitignored);
    ``config.yaml`` sigue almacenando solo el nombre de la variable de
    entorno conforme a ADR-011.
    """
    env_name = secrets_store.derive_env_name(role=payload.role, name=payload.name)
    secrets_store.put(env_name, payload.api_key)
    return StoreSecretResponse(api_key_env=env_name)


# ---------------------------------------------------------------------------
# GET /api/providers/config-state — current YAML + checksum for legacy CAS writes
# ---------------------------------------------------------------------------


@router.get("/config-state", response_model=ConfigStateResponse)
def get_config_state() -> ConfigStateResponse:
    """Retorna el cuerpo YAML en disco y su checksum SHA-256.

    Se mantiene para herramientas legadas/admin que necesitan una ruta
    explícita para guardar el cuerpo de la config. Bootstrappear el archivo
    de config en vivo es una preocupación del lifespan
    (``apps.api.main._bootstrap_config_if_missing``), así que esta ruta es
    libre de efectos secundarios; si el archivo realmente no existe, 404.
    """
    path = _config_path()
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"config not found: {path}")
    content, sha = config_io.read(path)
    return ConfigStateResponse(yaml=content, sha256=sha)


# ---------------------------------------------------------------------------
# GET /api/providers/summary
# ---------------------------------------------------------------------------


@router.get("/summary", response_model=ProvidersSummaryResponse)
def get_provider_summary() -> ProvidersSummaryResponse:
    """Resumen del ``config.yaml`` en disco."""
    path = _config_path()
    data = _load_config_dict(path)
    providers = data.get("providers", {}) or {}
    endpoints_count = len(providers) if isinstance(providers, dict) else 0

    def _opt_str(key: str) -> str | None:
        value = data.get(key)
        if value is None:
            return None
        return str(value)

    monthly_cap_raw = data.get("monthly_cap_usd")
    monthly_cap: float | None
    try:
        monthly_cap = float(monthly_cap_raw) if monthly_cap_raw is not None else None
    except (TypeError, ValueError):
        monthly_cap = None

    return ProvidersSummaryResponse(
        endpoints_count=endpoints_count,
        monthly_cap_usd=monthly_cap,
        brand_color=_opt_str("brand_color"),
        default_locale=_opt_str("default_locale"),
        export_preset=_opt_str("export_preset"),
    )


# Re-exporta Response para que los analizadores estáticos no descarten el
# import no utilizado del que pueden depender tests downstream si extienden
# este módulo.
__all__ = [
    "router",
    "ProviderHealthRow",
    "ProvidersSummaryResponse",
    "CreateEndpointRequest",
    "SaveEndpointsRequest",
    "SaveEndpointsResponse",
]
