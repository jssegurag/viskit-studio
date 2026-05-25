"""Wrapper de OCR respaldado por Vision-LLM.

Llama al rol de provider ``vision`` con ``tool_use=True`` para extraer texto
sobre la imagen como filas estructuradas :class:`TextBox`. Cae a partir
líneas de una respuesta en texto plano cuando el adapter no emite un payload
``structured`` (ej. providers que aún no soportan tool-use).

El wrapper de OCR está intencionalmente desacoplado del pipeline de la SOP —
la ruta del copywriter lo invoca directamente cuando necesita hacer OCR a
una imagen de referencia provista con el brief del kit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = [
    "OcrResult",
    "TextBox",
    "extract_text",
]


@dataclass(frozen=True, slots=True)
class TextBox:
    """Una región de texto sobre la imagen detectada por la pasada de OCR."""

    content: str
    bbox: tuple[int, int, int, int] | None
    confidence: float


@dataclass(frozen=True, slots=True)
class OcrResult:
    """Resultado agregado de la extracción OCR."""

    text_boxes: tuple[TextBox, ...]
    raw_response: dict[str, Any]


_OCR_PROMPT = (
    "Extract every visible text region from the image. Return JSON with "
    "key `text_boxes` whose value is an array of "
    "{content, bbox: [x,y,w,h] | null, confidence: 0-1}. Preserve reading order."
)


def _bbox_from_raw(raw: object) -> tuple[int, int, int, int] | None:
    if not isinstance(raw, list) or len(raw) != 4:
        return None
    try:
        return (int(raw[0]), int(raw[1]), int(raw[2]), int(raw[3]))
    except (TypeError, ValueError):
        return None


def _parse_structured(payload: dict[str, Any]) -> list[TextBox]:
    raw_boxes = payload.get("text_boxes")
    if not isinstance(raw_boxes, list):
        return []
    boxes: list[TextBox] = []
    for entry in raw_boxes:
        if not isinstance(entry, dict):
            continue
        content = entry.get("content")
        if not isinstance(content, str):
            continue
        conf_raw = entry.get("confidence", 1.0)
        try:
            confidence = float(conf_raw)
        except (TypeError, ValueError):
            confidence = 1.0
        boxes.append(
            TextBox(
                content=content,
                bbox=_bbox_from_raw(entry.get("bbox")),
                confidence=confidence,
            )
        )
    return boxes


def _parse_text_fallback(text: str | None) -> list[TextBox]:
    if not text:
        return []
    boxes: list[TextBox] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        boxes.append(TextBox(content=stripped, bbox=None, confidence=1.0))
    return boxes


def extract_text(
    image: bytes | str,
    *,
    registry: Any,
    prompt_hint: str = "",
) -> OcrResult:
    """Ejecuta OCR sobre *image* vía el rol de provider ``vision``.

    Args:
        image: bytes de la imagen o un string de URL/data-URI aceptado por
            el adapter.
        registry: objeto tipo registry que expone ``get(role)``.
        prompt_hint: instrucción extra opcional añadida al prompt de OCR
            por defecto (ej. "Focus on the product label only.").

    Returns:
        :class:`OcrResult` con las cajas de texto parseadas y el dict
        crudo de respuesta del adapter para trazabilidad.
    """
    adapter = registry.get("vision")
    prompt = _OCR_PROMPT
    if prompt_hint:
        prompt = prompt + "\n\nHint: " + prompt_hint

    response = adapter.analyze(image, prompt, tool_use=True)

    boxes: list[TextBox]
    if response.structured is not None:
        boxes = _parse_structured(response.structured)
    else:
        boxes = _parse_text_fallback(response.text)

    raw = response.raw if isinstance(response.raw, dict) else {}
    return OcrResult(text_boxes=tuple(boxes), raw_response=raw)
