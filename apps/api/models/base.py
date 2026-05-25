"""Base declarativa de SQLAlchemy compartida para todos los modelos ORM de apps/api.

Se requiere una única instancia de `Base` para que `Base.metadata` recopile cada
clase mapeada — declaraciones separadas de `Base` por archivo de modelo producen
silenciosamente registros de metadata independientes, rompiendo relaciones
futuras y cualquier operación a nivel de esquema como `metadata.create_all()`.
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
