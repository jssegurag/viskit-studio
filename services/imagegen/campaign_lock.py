"""Campaign Style Lock por kit — primer párrafo byte-equal para los 14 prompts.

Porta el concepto de *Campaign Style Lock* desde la referencia upstream
``ecom-details-image`` (README.md): cada imagen de un kit comparte un primer
párrafo idéntico que fija la paleta, el sistema de fuentes, el modo de
luz/composición y derivas prohibidas explícitas. Esto hace que un kit de
14 imágenes se sienta como una campaña continua en lugar de 14 renders
inconexos.

El lock es un valor puro: el mismo :class:`CampaignLock` → salida
byte-equal de :func:`render_lock_paragraph` en cada llamada. :func:`apply_lock`
antepone el párrafo de lock renderizado al cuerpo del prompt por imagen
usando un separador literal LF-LF para que los consumidores puedan
splitear en el primer ``\\n\\n`` y probar que la zona del lock es
byte-equal a lo largo de todo el kit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "CampaignLock",
    "apply_lock",
    "build_lock",
    "render_lock_paragraph",
]


# Tablas de palabras clave para escaneo de light-mode. Se hace match por
# `in` simple para mantener la inferencia determinística y fácil de testear.
# El orden es insignificante — buscamos primero cualquier hit warm, luego
# cualquier hit cool, y si no neutral.
_WARM_KEYWORDS: tuple[str, ...] = (
    "warm",
    "sunset",
    "amber",
    "gold",
    "ember",
    "tungsten",
)
_COOL_KEYWORDS: tuple[str, ...] = (
    "cool",
    "blue",
    "cold",
    "mist",
    "moonlit",
    "icy",
)


_DEFAULT_FONT_SYSTEM = "Source Han Sans CN (思源黑体) for zh; Inter for en"
_DEFAULT_COMPOSITION_MOTIF = "centered subject, generous whitespace"
_DEFAULT_PROHIBITED_DRIFTS: tuple[str, ...] = (
    "no palette drift",
    "no font swap",
    "no light-mode flip",
    "no perspective change",
)

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass(frozen=True, slots=True)
class CampaignLock:
    kit_id: str
    brand_color_hex: str
    secondary_color_hex: str | None
    font_system: str
    light_mode: Literal["warm", "cool", "neutral"]
    composition_motif: str
    prohibited_drifts: tuple[str, ...]
    locale: Literal["zh", "en", "es"]


def _infer_light_mode(style_prompt: str) -> Literal["warm", "cool", "neutral"]:
    lowered = style_prompt.lower()
    if any(k in lowered for k in _WARM_KEYWORDS):
        return "warm"
    if any(k in lowered for k in _COOL_KEYWORDS):
        return "cool"
    return "neutral"


def _normalise_hex(hex_value: str) -> str:
    if not _HEX_RE.match(hex_value):
        raise ValueError(f"campaign_lock: {hex_value!r} is not a valid #RRGGBB string")
    return "#" + hex_value[1:].upper()


def build_lock(
    kit_id: str,
    *,
    brand_color_hex: str,
    locale: Literal["zh", "en", "es"],
    style_prompt: str,
    secondary_color_hex: str | None = None,
) -> CampaignLock:
    """Construye un :class:`CampaignLock` para *kit_id*.

    El light-mode se infiere a partir de un escaneo de palabras clave de
    *style_prompt*; el escaneo es intencionalmente simple para que el
    comportamiento sea determinístico y testeable. Los defaults para
    sistema de fuentes, motivo de composición y derivas prohibidas son
    uniformes a lo largo de cada kit (campaign-lock por definición).
    """
    return CampaignLock(
        kit_id=kit_id,
        brand_color_hex=_normalise_hex(brand_color_hex),
        secondary_color_hex=_normalise_hex(secondary_color_hex)
        if secondary_color_hex
        else None,
        font_system=_DEFAULT_FONT_SYSTEM,
        light_mode=_infer_light_mode(style_prompt),
        composition_motif=_DEFAULT_COMPOSITION_MOTIF,
        prohibited_drifts=_DEFAULT_PROHIBITED_DRIFTS,
        locale=locale,
    )


def render_lock_paragraph(lock: CampaignLock) -> str:
    """Retorna el párrafo de lock determinístico como un único string multilínea.

    Función pura: el mismo :class:`CampaignLock` → salida byte-equal en cada
    llamada. Los consumidores splitean el prompt ensamblado en el primer
    ``\\n\\n`` para recuperar la zona del lock para verificación byte-equal.
    """
    secondary = (
        f" + {lock.secondary_color_hex}" if lock.secondary_color_hex else ""
    )
    drifts = "; ".join(lock.prohibited_drifts)
    return (
        f"[Campaign Lock: kit={lock.kit_id}]\n"
        f"Locale: {lock.locale}\n"
        f"Palette: {lock.brand_color_hex}{secondary}\n"
        f"Font system: {lock.font_system}\n"
        f"Light mode: {lock.light_mode}\n"
        f"Composition motif: {lock.composition_motif}\n"
        f"Prohibited drifts: {drifts}"
    )


def apply_lock(lock: CampaignLock, prompt_body: str) -> str:
    """Antepone ``render_lock_paragraph(lock)`` + ``\\n\\n`` literal a *prompt_body*.

    El separador de dos saltos de línea es la frontera de zona byte-estable
    a la que se ancla el test de byte-equal-first-paragraph.
    """
    return render_lock_paragraph(lock) + "\n\n" + prompt_body
