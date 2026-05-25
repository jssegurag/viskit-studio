"""POST /api/kits/{kit_id}/spec — genera la spec del kit de marketing.

Conecta :func:`services.copywriter.sop.generate_spec` +
:func:`services.copywriter.sop.render_markdown` +
:func:`services.copywriter.compliance.scorer.score_spec` y retorna el markdown
canónico ``spec.md`` junto con el scorecard de compliance.

Contrato bilingüe ADR-009:
  - zh: ``compliance.advisory == False``; las severidades hard-block pasan tal cual.
  - en: ``compliance.advisory == True``; las entradas hard_block del archivo de
        datos son degradadas a ``warning`` por la ruta de defensa en profundidad
        del scorer.
"""

from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from services.copywriter.compliance.scorer import score_spec
from services.copywriter.sop import (
    SellingPoint,
    SkuMeta,
    SopError,
    generate_spec,
    render_markdown,
)

router = APIRouter(prefix="/api/kits", tags=["copywriter"])


# ---------------------------------------------------------------------------
# Modelos de request / response
# ---------------------------------------------------------------------------


class SkuMetaIn(BaseModel):
    sku: str | None = None
    name: str | None = None
    brand: str
    category: str
    product_type: Literal["blue_hat", "sports", "general_food", "other"]
    price: float


class SellingPointIn(BaseModel):
    title: str
    priority: Literal["high", "medium", "low"]
    evidence: str


class SpecRequest(BaseModel):
    sku_meta: SkuMetaIn
    selling_points: list[SellingPointIn] = Field(min_length=1)
    locale: Literal["zh", "en", "es"]


class ViolationOut(BaseModel):
    rule_id: str
    severity: Literal["hard_block", "warning", "advisory"]
    location: str
    matched_text: str
    suggestion: str | None = None


class ComplianceOut(BaseModel):
    score: int
    violations: list[ViolationOut]
    advisory: bool
    locale: str


# ---------------------------------------------------------------------------
# SpecOut estructurado — forma idéntica al wire de apps.api.routes.kits.SpecIn,
# para que el New Kit Wizard (EPIC-8) pueda hacer round-trip de la respuesta de
# /spec directamente hacia /generate sin tener que re-derivar la spec
# estructurada en el cliente.
# ---------------------------------------------------------------------------


class ThreePieceOut(BaseModel):
    """Espejo de salida de ThreePieceIn en kits.py.

    Usa validation_alias + serialization_alias en ``copy_text`` para que la
    clave JSON pública sea ``copy`` (igualando el contrato de SpecIn) mientras
    el nombre del campo en Python evita ensombrecer ``BaseModel.copy()``.
    """

    model_config = ConfigDict(populate_by_name=True)

    visual: str
    copy_text: str = Field(validation_alias="copy", serialization_alias="copy")
    design_note: str


class HeroSectionOut(BaseModel):
    id: Literal["H1", "H2", "H3", "H4", "H5"]
    three_piece: ThreePieceOut


class DetailSectionOut(BaseModel):
    id: Literal["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"]
    three_piece: ThreePieceOut


class SpecOut(BaseModel):
    locale: Literal["zh", "en", "es"]
    sku_meta: SkuMetaIn
    selling_points: list[SellingPointIn]
    hero_sections: list[HeroSectionOut] = Field(min_length=5, max_length=5)
    detail_sections: list[DetailSectionOut] = Field(min_length=9, max_length=9)


class SpecResponse(BaseModel):
    spec_markdown: str
    spec: SpecOut
    compliance: ComplianceOut


# ---------------------------------------------------------------------------
# Ruta
# ---------------------------------------------------------------------------


@router.post("/{kit_id}/spec", response_model=SpecResponse)
async def create_spec(kit_id: str, req: Request, payload: SpecRequest) -> SpecResponse:
    """Genera la spec de marketing para *kit_id* en el locale solicitado."""
    registry = getattr(req.app.state, "registry", None)
    if registry is None:
        raise HTTPException(status_code=503, detail="registry not booted")

    # Completa los defaults de sku/name en la frontera de /spec.
    # name: el placeholder "未命名草稿" es aceptable aquí — /spec NO escribe en
    # product_catalogs, así que nunca aparece en el Dashboard.
    effective_sku = payload.sku_meta.sku or f"KIT-{int(time.time())}"
    effective_name = payload.sku_meta.name or "未命名草稿"
    sku_meta = SkuMeta(
        sku=effective_sku,
        name=effective_name,
        brand=payload.sku_meta.brand,
        category=payload.sku_meta.category,
        product_type=payload.sku_meta.product_type,
        price=payload.sku_meta.price,
    )
    selling_points = tuple(
        SellingPoint(
            title=sp.title,
            priority=sp.priority,
            evidence=sp.evidence,
        )
        for sp in payload.selling_points
    )

    try:
        spec = generate_spec(
            sku_meta,
            selling_points,
            locale=payload.locale,
            registry=registry,
        )
    except SopError as exc:
        raise HTTPException(status_code=502, detail=f"sop error: {exc}") from exc

    spec_markdown = render_markdown(spec)

    # Construir un mapping de secciones para el scoring — copy de las secciones
    # H/M + títulos de selling-points, ya que ambas superficies pueden contener
    # términos prohibidos. Se usa el índice como sufijo de la clave de sección
    # para que títulos duplicados de selling-points no colisionen.
    sections: dict[str, str] = {}
    for idx, sp in enumerate(selling_points):
        sections[f"selling_point.{idx}"] = sp.title + " " + sp.evidence
    for h in spec.hero_sections:
        sections[f"hero.{h.id}"] = (
            f"{h.three_piece.visual}\n{h.three_piece.copy}\n{h.three_piece.design_note}"
        )
    for m in spec.detail_sections:
        sections[f"detail.{m.id}"] = (
            f"{m.three_piece.visual}\n{m.three_piece.copy}\n{m.three_piece.design_note}"
        )

    scorecard = score_spec(sections, locale=payload.locale)

    spec_out = SpecOut(
        locale=spec.locale,
        sku_meta=SkuMetaIn(
            sku=spec.sku_meta.sku,
            name=spec.sku_meta.name,
            brand=spec.sku_meta.brand,
            category=spec.sku_meta.category,
            product_type=spec.sku_meta.product_type,
            price=spec.sku_meta.price,
        ),
        selling_points=[
            SellingPointIn(title=sp.title, priority=sp.priority, evidence=sp.evidence)
            for sp in spec.selling_points
        ],
        hero_sections=[
            HeroSectionOut(
                id=h.id,
                three_piece=ThreePieceOut(
                    visual=h.three_piece.visual,
                    copy_text=h.three_piece.copy,
                    design_note=h.three_piece.design_note,
                ),
            )
            for h in spec.hero_sections
        ],
        detail_sections=[
            DetailSectionOut(
                id=m.id,
                three_piece=ThreePieceOut(
                    visual=m.three_piece.visual,
                    copy_text=m.three_piece.copy,
                    design_note=m.three_piece.design_note,
                ),
            )
            for m in spec.detail_sections
        ],
    )

    return SpecResponse(
        spec_markdown=spec_markdown,
        spec=spec_out,
        compliance=ComplianceOut(
            score=scorecard.score,
            violations=[
                ViolationOut(
                    rule_id=v.rule_id,
                    severity=v.severity,
                    location=v.location,
                    matched_text=v.matched_text,
                    suggestion=v.suggestion,
                )
                for v in scorecard.violations
            ],
            advisory=scorecard.advisory,
            locale=scorecard.locale,
        ),
    )
