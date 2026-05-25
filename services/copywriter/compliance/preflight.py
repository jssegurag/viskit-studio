"""Compuerta de compliance pre-flight (ADR-005 v2 fail-loud).

Ejecuta **una sola** llamada al rol de provider ``compliance_screen`` contra
la unión de todos los prompts de image-gen ensamblados antes de que dispare
cualquier request de generación. Este es el guardrail del multiplicador de
costo: bindear mal ``compliance_screen`` a un modelo nivel Opus dispara el
gasto por kit de $0.04 → $2 (ver ADR-005).

Contratos duros ADR-005 v2 codificados aquí
-------------------------------------------
* ``compliance_screen`` es un rol REQUERIDO en el boot. Este módulo asume
  que :class:`services.providers.registry.Registry` ya impuso la presencia;
  el fallback v1 "no-op cuando el rol está ausente" se eliminó en v2.
* Defensa en profundidad: si en runtime el registry retorna ``None`` para
  el rol, :meth:`Registry.get` lanza :class:`ProviderConfigError` con
  código ``ERR-PROV-001``; este módulo **propaga** ese error (los callers
  en el orchestrator de EPIC-4B enrutan el kit a ``needs_review``).

API
---
* :class:`PreflightResult` — resultado de una invocación de preflight.
* :func:`run_preflight` — ejecuta la compuerta.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, cast

from services.copywriter.compliance.rules_loader import load_ruleset
from services.copywriter.compliance.scorer import Severity, Violation

logger = logging.getLogger(__name__)

__all__ = [
    "PreflightResult",
    "run_preflight",
]


@dataclass(frozen=True, slots=True)
class PreflightResult:
    """Resultado de una llamada de preflight."""

    passed: bool
    violations: tuple[Violation, ...]
    cost_estimate_usd: float


_SYSTEM_PROMPT_HEADER = (
    "You are a compliance screen. Inspect the user prompt for any of the "
    "hard-block terms listed below. Return a JSON object with key "
    "`violations` whose value is an array of "
    "{rule_id, matched_text, severity}. Use severity=hard_block exactly when "
    "the matched_text exactly matches a listed term."
)


def _build_system_prompt(locale: Literal["zh", "en", "es"]) -> str:
    """Concatena el header con las reglas hard_block del ruleset."""
    ruleset = load_ruleset(locale)
    lines = [
        f"- {ft.rule_id}: {ft.term}"
        for ft in ruleset.forbidden_terms
        if ft.severity == "hard_block"
    ]
    return _SYSTEM_PROMPT_HEADER + "\n\nHard-block rules:\n" + "\n".join(lines)


def _parse_violations(structured: dict[str, Any] | None) -> list[Violation]:
    """Parsea la respuesta estructurada del adapter a filas de Violation.

    Los valores de severity desconocidos caen por defecto a ``hard_block``
    (el lado más seguro de la compuerta) y emiten un log de warning para
    que los bugs del adapter aparezcan en observabilidad en lugar de
    misclasificarse silenciosamente.
    """
    if not structured:
        return []
    raw_violations = structured.get("violations")
    if not isinstance(raw_violations, list):
        return []
    out: list[Violation] = []
    for item in raw_violations:
        if not isinstance(item, dict):
            continue
        rule_id = item.get("rule_id")
        matched = item.get("matched_text", "")
        severity = item.get("severity", "hard_block")
        if not isinstance(rule_id, str) or not rule_id:
            continue
        if severity not in {"hard_block", "warning", "advisory"}:
            logger.warning(
                "preflight: adapter returned unknown severity %r for rule_id=%r; "
                "coercing to hard_block",
                severity,
                rule_id,
            )
            severity = "hard_block"
        out.append(
            Violation(
                rule_id=rule_id,
                severity=cast(Severity, severity),
                location="preflight",
                matched_text=matched if isinstance(matched, str) else "",
                suggestion=None,
            )
        )
    return out


def run_preflight(
    prompts: Sequence[str],
    *,
    registry: Any,
    locale: Literal["zh", "en", "es"] = "zh",
) -> PreflightResult:
    """Ejecuta la compuerta de preflight contra la unión de *prompts*.

    Args:
        prompts: cadenas de prompts de image-gen ensambladas (una por imagen).
        registry: objeto tipo registry que expone ``get(role)``. En una API
            correctamente arrancada esto es
            :class:`services.providers.registry.Registry`.
            ``registry.get('compliance_screen')`` se invoca **exactamente una vez**.
        locale: locale del ruleset para el constructor del system prompt.

    Returns:
        :class:`PreflightResult` con ``passed=False`` cuando alguna
        violación retornada tiene ``severity='hard_block'``.

    Raises:
        ProviderConfigError ``ERR-PROV-001``: cuando
            ``registry.get('compliance_screen')`` reporta el rol sin binding
            en runtime (defensa en profundidad ADR-005 v2). **No se traga** —
            los callers en el orchestrator de EPIC-4B enrutan el kit a
            ``needs_review`` con este error adjunto.
    """
    adapter = registry.get("compliance_screen")  # puede lanzar ProviderConfigError

    system_prompt = _build_system_prompt(locale)
    user_prompt = "\n\n---\n\n".join(prompts)
    full_prompt = system_prompt + "\n\n=== ASSEMBLED PROMPT UNION ===\n\n" + user_prompt

    # Firma de adapter estilo visión; la imagen son bytes vacíos para la
    # llamada de screening text-only (el rol compliance_screen es text-only en v1).
    response = adapter.analyze(b"", full_prompt, tool_use=True)

    violations = _parse_violations(response.structured)
    passed = all(v.severity != "hard_block" for v in violations)
    cost = 0.0
    if isinstance(response.raw, dict):
        cost_raw = response.raw.get("cost_usd", 0.0)
        if isinstance(cost_raw, (int, float)):
            cost = float(cost_raw)

    return PreflightResult(
        passed=passed,
        violations=tuple(violations),
        cost_estimate_usd=cost,
    )
