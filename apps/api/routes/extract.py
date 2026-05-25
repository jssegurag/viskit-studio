"""POST /api/kits/{kit_id}/extract — infiere campos del producto a partir de una imagen.

Retorna tuplas {value, confidence, reasoning} por campo (canónico de la spec
L35 "每字段的") usando el provider de visión del registry (cae a llm si visión
no está disponible).

GET /api/kits/_warmup/extract — sondeo ligero para precalentar la conexión del
provider de visión y que la primera llamada real a /extract llegue por una
ruta caliente.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError, field_validator

from services.providers.base import VisionLLM

logger = logging.getLogger(__name__)

_EXTRACT_TIMEOUT_SECONDS = 45.0

# NOTA: solapamiento intencional del prefijo /api/kits con kits.router +
# copywriter.router. FastAPI los integra limpiamente porque los sufijos de
# path son únicos (/{kit_id}/extract).
router = APIRouter(prefix="/api/kits", tags=["extract"])


# ---------------------------------------------------------------------------
# Modelos de request / response
# ---------------------------------------------------------------------------


class ExtractRequest(BaseModel):
    # MED-1: limita image_url a ~9 MB (considerando overhead de data: URI) para
    # prevenir OOM si se evade el chequeo de 8 MB del frontend.
    image_url: str = Field(max_length=12_000_000)
    description: str | None = Field(default=None, max_length=2_000)

    @field_validator("image_url")
    @classmethod
    def _validate_url_scheme(cls, v: str) -> str:
        if not (
            v.startswith("data:image/")
            or v.startswith("http://")
            or v.startswith("https://")
        ):
            raise ValueError("image_url must be data:image/* or http(s)://")
        return v


# HIGH-1: forma de tupla anidada por campo (canónico de la spec L35 "每字段的")
# Cada campo lleva su propio triple {value, confidence, reasoning}.
class FieldInference(BaseModel):
    value: Any
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


class ExtractResponse(BaseModel):
    name: FieldInference | None
    brand: FieldInference
    category: FieldInference
    product_type: FieldInference
    price: FieldInference | None
    brand_color_hex: FieldInference
    selling_points: list[FieldInference]


# ---------------------------------------------------------------------------
# System prompt para el provider de visión
# ---------------------------------------------------------------------------

_EXTRACT_SYSTEM_PROMPT = """You are a product-image analyst for an e-commerce marketing platform.
Analyse the provided product image (and optional text description) and infer product attributes.

Return STRICT JSON where EACH inferred field is shaped:
  {"value": <T>, "confidence": <float 0..1>, "reasoning": "<short explanation>"}

Top-level keys required:
  - name: product name string, or null if cannot infer
  - brand: brand name string
  - category: product category string (e.g. "零食", "美妆", "服装")
  - product_type: one of "blue_hat" | "sports" | "general_food" | "other"
  - price: numeric price estimate, or null if cannot infer
  - brand_color_hex: dominant brand color as #RRGGBB hex string
  - selling_points: list of objects [{value: {title, priority, evidence}, confidence, reasoning}]
    where priority is one of "high" | "medium" | "low"

All confidence values are floats in [0, 1]. Use 0.0 when you cannot infer a field.
Return ONLY the JSON object — no markdown fences, no preamble.
"""


def _build_prompt(description: str | None) -> str:
    base = "Analyse this product image and return the structured JSON as instructed."
    if description:
        base += f"\n\nAdditional product description provided by the user:\n{description}"
    return base


def _normalize_provider_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Tolera wrappers del provider preservando el esquema público de respuesta."""
    if "selling_points" not in data:
        data["selling_points"] = []
        return data

    selling_points = data["selling_points"]
    if isinstance(selling_points, dict) and isinstance(selling_points.get("value"), list):
        selling_points = selling_points["value"]

    if isinstance(selling_points, list):
        normalized: list[Any] = []
        for point in selling_points:
            if isinstance(point, dict) and {"value", "confidence", "reasoning"} <= set(point):
                normalized.append(point)
                continue
            if isinstance(point, dict):
                title = str(point.get("title") or point.get("name") or "").strip()
                evidence = str(point.get("evidence") or point.get("description") or "").strip()
                value = {
                    "title": title or evidence or "卖点",
                    "priority": point.get("priority") or "medium",
                    "evidence": evidence or title,
                }
                normalized.append(
                    {
                        "value": value,
                        "confidence": float(point.get("confidence") or 0.75),
                        "reasoning": str(
                            point.get("reasoning") or evidence or title or "模型返回卖点"
                        ),
                    }
                )
                continue
            text_value = str(point).strip()
            if text_value:
                normalized.append(
                    {
                        "value": {
                            "title": text_value,
                            "priority": "medium",
                            "evidence": text_value,
                        },
                        "confidence": 0.7,
                        "reasoning": "模型返回文本卖点",
                    }
                )
        data["selling_points"] = normalized

    return data


def _parse_vision_response(raw_text: str) -> ExtractResponse:
    """Parsea el texto JSON del provider de visión a ExtractResponse.

    Lanza HTTPException 502 ante JSON malformado o desajuste de esquema.
    """
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.warning("vision provider returned non-JSON during extract: %s", exc)
        raise HTTPException(status_code=502, detail="vision provider returned non-JSON") from exc

    if not isinstance(data, dict):
        logger.warning("vision provider returned non-object JSON during extract: %r", data)
        raise HTTPException(status_code=502, detail="vision provider returned invalid JSON")

    data = _normalize_provider_payload(data)

    try:
        return ExtractResponse.model_validate(data)
    except ValidationError as exc:
        logger.warning(
            "vision provider response failed schema validation: %s; keys=%s",
            exc,
            sorted(data.keys()),
        )
        raise HTTPException(
            status_code=502,
            detail="vision provider did not return required product fields",
        ) from exc


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------


@router.get("/_warmup/extract", status_code=204)
async def warmup_extract(req: Request) -> Response:
    """Precalienta la conexión del provider de visión para que la primera llamada a /extract llegue caliente.

    Deliberadamente usa probe(timeout=5) — una desviación de 5s respecto al
    default de 30s porque este es un warmup best-effort y fire-and-forget;
    tragamos todas las fallas y siempre retornamos 204 para que el frontend
    nunca vea un error.
    """
    registry = getattr(req.app.state, "registry", None)
    if registry is not None:
        try:
            adapter = registry.get("vision")
            adapter.probe(timeout=5)
        except Exception:
            pass  # la falla del warmup es silenciosa — nunca se propaga a quien invoca
    return Response(status_code=204)


@router.post("/{kit_id}/extract", response_model=ExtractResponse)
async def extract(
    kit_id: str,
    req: Request,
    payload: ExtractRequest,
) -> ExtractResponse:
    """Extrae inferencias por campo a partir de una imagen de producto.

    Usa el provider de visión (rol "vision" del registry); cae a "llm" si el
    rol de visión no está disponible (mitigación R2).

    Guarda de prefijo reservado: POST con kit_id='_warmup' retorna 404 —
    defensa ante colisión POST con el endpoint de warmup GET /_warmup/extract.
    """
    # Guarda del prefijo de warmup — paranoia: GET /_warmup/extract es distinto
    # (GET vs POST), pero un futuro cambio en el orden de rutas podría provocar
    # una colisión POST.
    if kit_id == "_warmup":
        raise HTTPException(status_code=404, detail="reserved kit_id: _warmup")

    registry = getattr(req.app.state, "registry", None)
    if registry is None:
        raise HTTPException(status_code=503, detail="registry not booted")

    # Resuelve el adapter: visión preferido, llm como fallback (R2).
    adapter: Any = None
    for role in ("vision", "llm"):
        try:
            adapter = registry.get(role)
            break
        except KeyError:
            continue
    if adapter is None:
        raise HTTPException(status_code=503, detail="no vision or llm provider available")

    prompt = _build_prompt(payload.description)
    vision_prompt = f"{_EXTRACT_SYSTEM_PROMPT}\n\n{prompt}"

    try:
        if isinstance(adapter, VisionLLM):
            vision_resp = await asyncio.wait_for(
                asyncio.to_thread(
                    adapter.analyze,
                    payload.image_url,
                    vision_prompt,
                    tool_use=False,
                ),
                timeout=_EXTRACT_TIMEOUT_SECONDS,
            )
            raw_text = vision_resp.text or ""
        else:
            # Fallback: ChatLLM — incluye image_url en el texto del prompt
            from services.providers.base import Message

            messages = [
                Message(role="system", content=_EXTRACT_SYSTEM_PROMPT),
                Message(
                    role="user",
                    content=f"Image URL: {payload.image_url}\n\n{prompt}",
                ),
            ]
            chat_resp = await asyncio.wait_for(
                asyncio.to_thread(adapter.complete, messages),
                timeout=_EXTRACT_TIMEOUT_SECONDS,
            )
            raw_text = chat_resp.text
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="vision provider timed out") from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        logger.warning("vision provider returned HTTP %s during extract", status)
        raise HTTPException(
            status_code=503,
            detail=f"vision provider unavailable ({status})",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning("vision provider request failed during extract: %s", exc)
        raise HTTPException(status_code=503, detail="vision provider request failed") from exc

    return _parse_vision_response(raw_text)
