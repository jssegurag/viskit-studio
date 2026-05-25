"""Loader del ruleset de compliance.

Carga los archivos YAML por locale empaquetados en ``services/copywriter/
compliance/rules/{zh,en}.yaml`` a instancias tipadas de :class:`Ruleset`.
El loader es deliberadamente liviano en esquema — valida los bits que
necesita :mod:`services.copywriter.compliance.scorer` y solo rechaza errores
estructurales que corromperían el scoring downstream.

Referencias ADR:
  - ADR-005: ``compliance_screen`` es un rol de provider requerido; los datos
    de reglas aquí los consumen tanto el scorer basado en reglas como el
    constructor del system prompt LLM de pre-flight.
  - ADR-009: ``zh`` es enforcing (hard-blocking); ``en`` es solo advisory —
    el loader expone :attr:`Ruleset.advisory_mode` para que el scorer pueda
    degradar severidades defensivamente, incluso si una edición futura de
    datos cuela un ``hard_block`` en ``en.yaml``.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml

__all__ = [
    "ForbiddenTerm",
    "Ruleset",
    "RulesetLoadError",
    "SUPPORTED_LOCALES",
    "load_ruleset",
]


SUPPORTED_LOCALES: frozenset[str] = frozenset({"zh", "en", "es"})

# El locale `es` no tiene su propio ruleset YAML; reutiliza el de `en` (advisory).
# El advisory mode protege la salida si futuros editores cuelan severidad
# hard_block.
_LOCALE_FALLBACK: dict[str, str] = {"es": "en"}

Severity = Literal["hard_block", "warning", "advisory"]
_VALID_SEVERITIES: frozenset[str] = frozenset({"hard_block", "warning", "advisory"})


class RulesetLoadError(ValueError):
    """Se lanza cuando el archivo YAML de datos es estructuralmente inválido."""


@dataclass(frozen=True, slots=True)
class ForbiddenTerm:
    """Una fila del ruleset de compliance."""

    rule_id: str
    term: str
    severity: Severity
    tier: str
    suggestion: str | None


@dataclass(frozen=True, slots=True)
class Ruleset:
    """Ruleset cargado para un único locale.

    ``tiers`` mapea tier-name -> tupla de términos prohibidos (preserva el
    orden del YAML). ``forbidden_terms`` es la lista plana a lo largo de
    todos los tiers para callers a los que no les importa la estructura de
    tier (ej. el loop principal de matching del scorer). ``advisory_mode``
    es ``True`` para cualquier locale cuyo campo ``mode`` a nivel raíz sea
    ``"warning-only"`` — el scorer lee esta flag para degradar severidades
    y setear ``ScoreResult.advisory``.
    """

    locale: str
    tiers: dict[str, tuple[ForbiddenTerm, ...]]
    forbidden_terms: tuple[ForbiddenTerm, ...]
    advisory_mode: bool
    rule_count: int


def _rules_dir() -> Path:
    return Path(__file__).parent / "rules"


@lru_cache(maxsize=4)
def load_ruleset(locale: Literal["zh", "en", "es"]) -> Ruleset:
    """Carga y valida el ruleset YAML para *locale*.

    Cacheado porque los archivos de reglas son inmutables en disco y los
    consumidores (``scorer.score_spec``, ``preflight.run_preflight``) lo
    golpean en cada request. :class:`Ruleset` es un dataclass frozen con
    miembros tipo tupla frozen, así que el valor compartido del caché es
    seguro de entregar.

    Raises:
        ValueError: si *locale* no está en :data:`SUPPORTED_LOCALES`.
        RulesetLoadError: si el archivo YAML falta o es estructuralmente
            inválido (claves faltantes, severity desconocido, rule_id duplicado).
    """
    if locale not in SUPPORTED_LOCALES:
        raise ValueError(
            f"unsupported locale {locale!r}; expected one of {sorted(SUPPORTED_LOCALES)}"
        )

    source_locale = _LOCALE_FALLBACK.get(locale, locale)
    path = _rules_dir() / f"{source_locale}.yaml"
    if not path.is_file():
        raise RulesetLoadError(f"ruleset file not found: {path}")

    raw_obj = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw_obj, dict):
        raise RulesetLoadError(f"ruleset {path.name}: top-level must be a mapping")

    if raw_obj.get("locale") != source_locale:
        raise RulesetLoadError(
            f"ruleset {path.name}: locale field {raw_obj.get('locale')!r} != expected {source_locale!r}"
        )

    mode = raw_obj.get("mode", "enforcing")
    advisory_mode = mode == "warning-only"

    tiers_raw = raw_obj.get("tiers")
    if not isinstance(tiers_raw, dict) or not tiers_raw:
        raise RulesetLoadError(f"ruleset {path.name}: missing or empty 'tiers' mapping")

    tiers: dict[str, tuple[ForbiddenTerm, ...]] = {}
    flat: list[ForbiddenTerm] = []
    seen_ids: set[str] = set()

    for tier_name, tier_body in tiers_raw.items():
        if not isinstance(tier_body, dict):
            raise RulesetLoadError(f"ruleset {path.name}: tier {tier_name!r} must be a mapping")
        terms_raw = tier_body.get("forbidden_terms")
        if not isinstance(terms_raw, list) or not terms_raw:
            raise RulesetLoadError(
                f"ruleset {path.name}: tier {tier_name!r} missing non-empty 'forbidden_terms'"
            )

        terms_for_tier: list[ForbiddenTerm] = []
        for entry in terms_raw:
            if not isinstance(entry, dict):
                raise RulesetLoadError(
                    f"ruleset {path.name}: tier {tier_name!r} entry must be a mapping"
                )
            rule_id = entry.get("rule_id")
            term_text = entry.get("term")
            severity = entry.get("severity")
            suggestion = entry.get("suggestion")
            if not isinstance(rule_id, str) or not rule_id:
                raise RulesetLoadError(
                    f"ruleset {path.name}: entry in tier {tier_name!r} missing rule_id"
                )
            if not isinstance(term_text, str) or not term_text:
                raise RulesetLoadError(
                    f"ruleset {path.name}: rule_id {rule_id!r} missing term"
                )
            if severity not in _VALID_SEVERITIES:
                raise RulesetLoadError(
                    f"ruleset {path.name}: rule_id {rule_id!r} has unknown severity "
                    f"{severity!r}; expected one of {sorted(_VALID_SEVERITIES)}"
                )
            if rule_id in seen_ids:
                raise RulesetLoadError(
                    f"ruleset {path.name}: duplicate rule_id {rule_id!r}"
                )
            seen_ids.add(rule_id)

            ft = ForbiddenTerm(
                rule_id=rule_id,
                term=term_text,
                severity=severity,
                tier=tier_name,
                suggestion=suggestion if isinstance(suggestion, str) else None,
            )
            terms_for_tier.append(ft)
            flat.append(ft)

        tiers[tier_name] = tuple(terms_for_tier)

    return Ruleset(
        locale=locale,
        tiers=tiers,
        forbidden_terms=tuple(flat),
        advisory_mode=advisory_mode,
        rule_count=len(flat),
    )
