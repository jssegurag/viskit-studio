"""GET /api/onboarding/needed — predicado Critic OD-5.

Retorna ``{needs_onboarding: bool}`` derivado del predicado v2::

    EXISTS (SELECT 1 FROM users
            WHERE password_hash IS NOT NULL AND length(password_hash) > 0)

Cuando el predicado es TRUE (existe un usuario con hash real), NO se necesita
onboarding. Cuando es FALSE (no hay usuarios, o todas las filas de
users.password_hash son NULL/vacías), sí se necesita onboarding.

Caso borde de fila parcial: la columna ``users.password_hash`` lleva las
restricciones ``CHECK (length(password_hash) > 0)`` y ``NOT NULL``, por lo
que la rama "existe una fila con hash NULL" es imposible a nivel de BD en
producción. El predicado SQL es defensivo igualmente ante valores NULL y
cadenas vacías por robustez forense (y por tests que se saltan la capa de
aplicación e insertan filas vía conexión directa).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from apps.api.lib.db import get_session

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


class OnboardingNeededResponse(BaseModel):
    needs_onboarding: bool


@router.get("/needed", response_model=OnboardingNeededResponse)
def get_onboarding_needed(
    session: Annotated[Session, Depends(get_session)],
) -> OnboardingNeededResponse:
    """Retorna si se necesita onboarding para este workspace."""
    row = session.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM users"
            " WHERE password_hash IS NOT NULL AND length(password_hash) > 0)"
        )
    ).scalar()
    has_user = bool(row)
    return OnboardingNeededResponse(needs_onboarding=not has_user)
