"""Lectura y escritura del fichero `.env` de PatchLens.

Guarda la configuración del proveedor `api-key` (`OPENAI_API_KEY` y `OPENAI_BASE_URL`)
para que sobreviva a reinicios del backend y la usen también las órdenes de la CLI.
El fichero está en `.gitignore` y se escribe con permisos 600.
"""

import os
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent / ".env"


def env_path() -> Path:
    """Ruta efectiva de `.env`; `PATCHLENS_ENV_FILE` permite aislarla (por ejemplo, en tests)."""
    override = os.environ.get("PATCHLENS_ENV_FILE", "").strip()
    return Path(override) if override else ENV_PATH


def _parse_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    key, value = stripped.split("=", 1)
    key = key.strip().removeprefix("export ").strip()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return (key, value) if key else None


def load_env(path: Path | None = None) -> dict[str, str]:
    """Carga `.env` en `os.environ` sin sobrescribir variables ya definidas; devuelve lo leído."""
    env_file = path or env_path()
    if not env_file.is_file():
        return {}
    values: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        parsed = _parse_line(line)
        if parsed:
            values[parsed[0]] = parsed[1]
    for key, value in values.items():
        os.environ.setdefault(key, value)
    return values


def save_env(updates: dict[str, str | None], path: Path | None = None) -> None:
    """Actualiza o elimina (`None`) claves de `.env` conservando el resto de líneas."""
    env_file = path or env_path()
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []
    pending = dict(updates)
    kept: list[str] = []
    for line in lines:
        parsed = _parse_line(line)
        if parsed and parsed[0] in pending:
            value = pending.pop(parsed[0])
            if value is not None:
                kept.append(f"{parsed[0]}={value}")
            continue
        kept.append(line)
    kept.extend(f"{key}={value}" for key, value in pending.items() if value is not None)

    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write("\n".join(kept) + ("\n" if kept else ""))
    os.chmod(env_file, 0o600)
