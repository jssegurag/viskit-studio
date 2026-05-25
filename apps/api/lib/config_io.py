"""
ADR-010 config_io — bloqueo de archivos + checksum + Semántica de Bloqueo v2.

API del módulo:
    read(path)  -> (contenido, checksum)
    write(path, expected_checksum, new_content) -> (new_checksum, http_status)

Semántica de bloqueo:
  1. fcntl.flock LOCK_SH para lectura, LOCK_EX para escritura.
  2. Timeout de 5 segundos para LOCK_EX vía bucle LOCK_NB + sleeps de 100ms.
     Al expirar: lanza ConfigLockTimeoutError (ERR-CFG-001), HTTP 503, Retry-After: 2.
  3. Estabilidad del inodo: stat antes y después de adquirir el bloqueo.
     Si st_ino cambió, lanza ConfigInodeChangedError (ERR-CFG-002), HTTP 409.
  4. Limpieza de centinelas obsoletos: el archivo lateral *.lock contiene el PID
     del escritor. Si el PID está muerto (os.kill lanza ProcessLookupError), se
     limpia y se registra WARN ConfigStaleSentinelReapedError (ERR-CFG-003).
     No es un error para quien invoca.
  5. Checksum: SHA-256 del contenido. write() requiere que expected_checksum
     coincida; si no, lanza ConfigChecksumMismatchError, HTTP 409.
"""

from __future__ import annotations

import fcntl
import hashlib
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_LOCK_TIMEOUT_S = 5.0
_LOCK_SLEEP_S = 0.1


# ---------------------------------------------------------------------------
# Jerarquía de excepciones
# ---------------------------------------------------------------------------

class ConfigIOError(Exception):
    """Clase base para todos los errores de config_io."""
    error_code: str = "ERR-CFG-000"
    http_status: int = 500


class ConfigLockTimeoutError(ConfigIOError):
    """ERR-CFG-001 — no se pudo adquirir LOCK_EX dentro del timeout."""
    error_code = "ERR-CFG-001"
    http_status = 503
    retry_after = 2


class ConfigInodeChangedError(ConfigIOError):
    """ERR-CFG-002 — el inodo cambió durante la adquisición del bloqueo (condición de carrera mv)."""
    error_code = "ERR-CFG-002"
    http_status = 409


class ConfigStaleSentinelReapedError(ConfigIOError):
    """ERR-CFG-003 — se limpió un centinela *.lock obsoleto (PID muerto). Solo WARN."""
    error_code = "ERR-CFG-003"
    http_status = 200  # No es un error de quien invoca


class ConfigChecksumMismatchError(ConfigIOError):
    """HTTP 409 — expected_checksum no coincide con el checksum actual del archivo."""
    error_code = "ERR-CFG-004"
    http_status = 409


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _sha256(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def _sentinel_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".lock")


def _reap_stale_sentinel(sentinel: Path) -> None:
    """Lee el PID del centinela; si el proceso está muerto, borra el archivo y registra WARN."""
    if not sentinel.exists():
        return
    try:
        pid_text = sentinel.read_text().strip()
        pid = int(pid_text)
    except (ValueError, OSError):
        # Centinela corrupto — eliminarlo
        try:
            sentinel.unlink(missing_ok=True)
        except OSError:
            pass
        return

    pid_alive = True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        pid_alive = False
    except PermissionError:
        # El proceso existe pero no podemos enviarle señales — tratarlo como vivo
        pid_alive = True

    if not pid_alive:
        try:
            sentinel.unlink(missing_ok=True)
        except OSError:
            pass
        logger.warning(
            "Stale sentinel reaped for %s (dead PID %s); error_code=%s",
            str(sentinel),
            pid,
            ConfigStaleSentinelReapedError.error_code,
        )


def _write_sentinel(sentinel: Path) -> None:
    try:
        sentinel.write_text(str(os.getpid()))
    except OSError:
        pass


def _remove_sentinel(sentinel: Path) -> None:
    try:
        sentinel.unlink(missing_ok=True)
    except OSError:
        pass


def _acquire_exclusive_lock(fd: int, path: Path) -> None:
    """
    Adquiere LOCK_EX con un timeout de 5 segundos mediante polling con LOCK_NB.
    Lanza ConfigLockTimeoutError cuando expira.
    """
    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            pass
        if time.monotonic() >= deadline:
            raise ConfigLockTimeoutError(
                f"Could not acquire LOCK_EX on {path} within {_LOCK_TIMEOUT_S}s"
            )
        time.sleep(_LOCK_SLEEP_S)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def read(path: Path) -> tuple[str, str]:
    """
    Adquiere LOCK_SH, lee el archivo y retorna (contenido, sha256_checksum).
    """
    with open(path) as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_SH)
        try:
            content = fh.read()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    checksum = _sha256(content)
    return content, checksum


def write(path: Path, expected_checksum: str, new_content: str) -> tuple[str, int]:
    """
    Adquiere LOCK_EX (con timeout de 5s), verifica la estabilidad del inodo,
    verifica el checksum, escribe el nuevo contenido y retorna (new_checksum, 200).

    Raises:
        ConfigLockTimeoutError     — no se pudo adquirir el bloqueo a tiempo (HTTP 503)
        ConfigInodeChangedError    — el inodo se intercambió durante la espera (HTTP 409)
        ConfigChecksumMismatchError — expected_checksum desactualizado (HTTP 409)
    """
    sentinel = _sentinel_path(path)

    # Paso 1: limpiar centinela obsoleto antes de intentar el bloqueo
    _reap_stale_sentinel(sentinel)

    # Paso 2: hacer stat del inodo ANTES de adquirir el bloqueo
    try:
        stat_before = os.stat(path)
    except FileNotFoundError:
        stat_before = None

    inode_before = stat_before.st_ino if stat_before else None

    # Paso 3: abrir y adquirir LOCK_EX
    with open(path, "r+") as fh:
        fd = fh.fileno()

        # Escribimos nuestro PID en el centinela para que otros nos detecten
        _write_sentinel(sentinel)
        try:
            _acquire_exclusive_lock(fd, path)

            # Paso 4: hacer stat del inodo DESPUÉS de adquirir el bloqueo
            try:
                stat_after = os.stat(path)
                inode_after = stat_after.st_ino
            except FileNotFoundError:
                inode_after = None

            if inode_before != inode_after:
                raise ConfigInodeChangedError(
                    f"Inode changed for {path} during lock acquisition "
                    f"(before={inode_before}, after={inode_after})"
                )

            # Paso 5: verificar checksum
            content = fh.read()
            current_checksum = _sha256(content)
            if current_checksum != expected_checksum:
                raise ConfigChecksumMismatchError(
                    f"Checksum mismatch for {path}: "
                    f"expected={expected_checksum!r}, current={current_checksum!r}"
                )

            # Paso 6: escribir el nuevo contenido
            fh.seek(0)
            fh.write(new_content)
            fh.truncate()
            fh.flush()
            os.fsync(fd)

        finally:
            _remove_sentinel(sentinel)
            fcntl.flock(fd, fcntl.LOCK_UN)

    new_checksum = _sha256(new_content)
    return new_checksum, 200
