"""Esquema del wrapper de análisis dinámico en VM para el agente."""

from typing import Any


def get_run_dynamic_schema(allow_internet: bool = False) -> dict[str, Any]:
    """Esquema JSON de `run_dynamic_analysis` (expone `allow_internet_access` solo si está permitido)."""
    properties: dict[str, Any] = {
        "prepare": {"type": "string", "description": "Comando opcional de preparación en la VM antes de ejecutar."},
        "args": {"type": "array", "items": {"type": "string"}, "description": "Argumentos de línea de comandos para el binario."},
        "timeout": {"type": "integer", "minimum": 1, "maximum": 300, "description": "Tiempo límite en segundos (1-300)."},
    }
    if allow_internet:
        properties["allow_internet_access"] = {"type": "boolean", "description": "Habilitar acceso a Internet en la VM."}
    return {
        "type": "function",
        "name": "run_dynamic_analysis",
        "description": (
            "Ejecutar ambos binarios (old y new) en la VM QEMU bajo strace con el escenario indicado. "
            "Sujeto al límite de intentos por turno. Las salidas extensas se consultan con read_dynamic_output y search_dynamic_output."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }
