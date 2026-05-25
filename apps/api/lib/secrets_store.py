"""Almacén local de secretos para Viskit Studio.

Archivo JSON single-tenant ignorado por git que mapea nombres ``api_key_env``
→ valores de secretos en texto plano. Se carga en ``os.environ`` al arrancar
el lifespan para que el resto del stack siga leyendo claves vía
``os.environ.get(name)`` exactamente como antes — sin cambios en los adaptadores.

ADR-011 prohíbe secretos en texto plano dentro de ``config.yaml`` (el archivo
versionado). Este módulo es la vía de escape: un archivo lateral aparte,
ignorado por git, en el que el operador puede escribir desde la UI web
cuando no quiere gestionar variables de entorno manualmente.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

__all__ = ["secrets_path", "load_into_env", "put", "get", "derive_env_name"]


def secrets_path() -> Path:
    """Resuelve la ruta del JSON de secretos en el momento de la llamada.

    Se puede sobrescribir vía la variable de entorno ``SECRETS_PATH`` para
    tests. Por defecto es ``data/secrets.json`` bajo el directorio actual.
    """
    return Path(os.environ.get("SECRETS_PATH", "data/secrets.json"))


def _read(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items() if isinstance(v, str)}


def load_into_env(path: Path | None = None) -> int:
    """Lee el archivo de secretos e inyecta en ``os.environ`` los nombres que no estén definidos.

    Los valores existentes de las variables de entorno tienen prioridad — el
    archivo es un fallback para que el operador todavía pueda sobrescribir
    desde la shell para pruebas puntuales. Retorna la cantidad de nombres
    efectivamente inyectados.
    """
    secrets = _read(path or secrets_path())
    injected = 0
    for name, value in secrets.items():
        if not os.environ.get(name):
            os.environ[name] = value
            injected += 1
    return injected


_SLUG_RE = re.compile(r"[^A-Z0-9]+")


def derive_env_name(*, role: str, name: str) -> str:
    """Construye un nombre determinístico de variable de entorno a partir del nombre del endpoint + role.

    Ej: ``role="embedding"``, ``name="Gemini Embedding"`` →
    ``"VISKIT_EMBEDDING_GEMINI_EMBEDDING"``.

    **Comportamiento ante colisiones:** dos endpoints cuyo ``role`` + ``name``
    slugificado produzcan la misma cadena comparten una entrada — :func:`put`
    sobrescribirá silenciosamente el secreto anterior. Quien invoca es
    responsable de mantener nombres únicos (la UI de alta de endpoint usa el
    campo ``name`` escrito por el usuario para esto).
    """
    raw = f"VISKIT_{role}_{name}".upper()
    slug = _SLUG_RE.sub("_", raw).strip("_")
    return slug or f"VISKIT_{role.upper()}_UNNAMED"


def put(name: str, value: str, path: Path | None = None) -> None:
    """Persiste ``name=value`` en el archivo de secretos y lo inyecta en ``os.environ``.

    Escritura atómica vía archivo temporal + rename para que un crash a la
    mitad de la escritura no pueda truncar el archivo existente. El directorio
    padre se fuerza a ``0o700`` y el archivo a ``0o600`` para que las claves
    en texto plano no sean legibles por todo el mundo.
    """
    target = path or secrets_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.parent.chmod(0o700)
    except OSError:
        pass
    existing = _read(target)
    existing[name] = value
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(existing, indent=2, sort_keys=True))
    tmp.chmod(0o600)
    tmp.replace(target)
    os.environ[name] = value


def get(name: str, path: Path | None = None) -> str | None:
    """Retorna un secreto guardado a través del archivo local de secretos, si existe.

    Deliberadamente no recurre a ``os.environ``: las credenciales provistas
    desde la shell permanecen como solo-escritura desde la UI web.
    """
    return _read(path or secrets_path()).get(name)
