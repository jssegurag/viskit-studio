"""Scorer de compliance basado en reglas.

Escanea un cuerpo de texto contra el ruleset por locale cargado por
:func:`services.copywriter.compliance.rules_loader.load_ruleset` y emite un
:class:`ScoreResult` con un score 0-100, una tupla ordenada de violaciones
y una flag ``advisory``.

Aspectos destacados de comportamiento
-------------------------------------
* **Aritmética del score** — arranca en 100; resta 5 por ``hard_block``, 3
  por ``warning``, 1 por ``advisory``. Acotado a ``[0, 100]``.
* **Degrado en para ADR-009 (defensa en profundidad)** — cuando el ruleset
  cargado está en ``advisory_mode`` (``en.yaml`` lleva ``mode:
  warning-only``), cualquier regla cuya severity en el archivo de datos haya
  pasado como ``hard_block`` se degrada a ``warning`` en tiempo de scoring
  *y* ``ScoreResult.advisory`` se setea a ``True``. Esto cumple el
  invariante de la spec "las violaciones en nunca producen
  severity=hard_block" incluso si el archivo de datos se muta después.

Superficie pública
------------------
* :class:`Violation` — un hit de regla detectado.
* :class:`ScoreResult` — score + violaciones + advisory + locale.
* :func:`score_text` — puntúa un único string bajo un ruleset ligado al locale.
* :func:`score_spec` — puntúa un mapping ``{section: text}`` y propaga el
  nombre de la sección al ``location`` de cada violación.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from services.copywriter.compliance.rules_loader import Ruleset, load_ruleset

__all__ = [
    "ScoreResult",
    "Violation",
    "_PENALTY",
    "_score_with_ruleset",
    "score_spec",
    "score_text",
]


Severity = Literal["hard_block", "warning", "advisory"]

# Penalizaciones del score — ver docstring del módulo.
_PENALTY: dict[str, int] = {"hard_block": 5, "warning": 3, "advisory": 1}


@dataclass(frozen=True, slots=True)
class Violation:
    """Un hit de regla detectado."""

    rule_id: str
    severity: Severity
    location: str
    matched_text: str
    suggestion: str | None


@dataclass(frozen=True, slots=True)
class ScoreResult:
    """Salida agregada del scoring de compliance."""

    score: int
    violations: tuple[Violation, ...]
    advisory: bool
    locale: str


def _maybe_downgrade(severity: Severity, advisory_mode: bool) -> Severity:
    """Degrada hard_block → warning para rulesets en advisory-mode (ADR-009)."""
    if advisory_mode and severity == "hard_block":
        return "warning"
    return severity


def _scan(text: str, ruleset: Ruleset, location: str) -> list[Violation]:
    """Retorna una Violation por ocurrencia de forbidden-term en *text*.

    Cada término prohibido produce a lo sumo una Violation por cuerpo de
    texto (solo nos importa que la regla disparó, no cuántas veces).
    """
    if not text:
        return []
    hits: list[Violation] = []
    for ft in ruleset.forbidden_terms:
        if ft.term in text:
            hits.append(
                Violation(
                    rule_id=ft.rule_id,
                    severity=_maybe_downgrade(ft.severity, ruleset.advisory_mode),
                    location=location,
                    matched_text=ft.term,
                    suggestion=ft.suggestion,
                )
            )
    return hits


def _compute_score(violations: list[Violation] | tuple[Violation, ...]) -> int:
    penalty = sum(_PENALTY[v.severity] for v in violations)
    return max(0, 100 - penalty)


def _score_with_ruleset(
    text: str, ruleset: Ruleset, *, location: str = "unknown"
) -> ScoreResult:
    """Punto de entrada interno — puntúa contra un ruleset ya cargado.

    Expuesto para tests que necesitan inyectar un ruleset sintético (ej.
    para verificar que el degrado de hard_block en advisory-mode dispara
    incluso si el en.yaml empaquetado se edita luego para quitar todas las
    entradas hard_block).
    """
    violations = _scan(text, ruleset, location)
    return ScoreResult(
        score=_compute_score(violations),
        violations=tuple(violations),
        advisory=ruleset.advisory_mode,
        locale=ruleset.locale,
    )


def score_text(
    text: str,
    *,
    locale: Literal["zh", "en", "es"],
    location: str = "unknown",
) -> ScoreResult:
    """Puntúa un único cuerpo de texto bajo el ruleset ligado al locale."""
    ruleset = load_ruleset(locale)
    return _score_with_ruleset(text, ruleset, location=location)


def score_spec(
    spec_sections: Mapping[str, str],
    *,
    locale: Literal["zh", "en", "es"],
) -> ScoreResult:
    """Puntúa un mapping ``{section_name: section_text}``.

    El ``location`` de cada violación se setea al nombre de la sección de la
    que provino. El score agregado usa la misma aritmética de penalización
    que :func:`score_text`, sumada a lo largo de todas las secciones.
    """
    ruleset = load_ruleset(locale)
    all_violations: list[Violation] = []
    for section_name, section_text in spec_sections.items():
        all_violations.extend(_scan(section_text, ruleset, section_name))
    return ScoreResult(
        score=_compute_score(all_violations),
        violations=tuple(all_violations),
        advisory=ruleset.advisory_mode,
        locale=ruleset.locale,
    )


# ``_score_with_ruleset`` y ``_PENALTY`` se exportan bajo nombres con guión
# bajo inicial para que el módulo de tests pueda verificar el degrado de
# advisory-mode independientemente del en.yaml empaquetado (que
# legítimamente se distribuye con cero entradas hard_block).
