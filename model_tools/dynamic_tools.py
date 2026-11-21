"""Wrapper acotado de análisis dinámico en VM para el agente (sin estado global)."""

from pathlib import Path
from typing import Any, Callable

from . import aux_tools
from .schema_tools.dynamic_tools_schemas import get_run_dynamic_schema

MAX_INLINE = 4_000


def create_dynamic_runner(
    old_bin: Path | str,
    new_bin: Path | str,
    project_name: str,
    settings: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], dict[str, Callable[..., Any]]]:
    max_runs = int(settings.get("model_max_runs", 0)) if settings and settings.get("model_enabled") else 0
    if max_runs < 1:
        return [], {}

    allow_internet = bool(settings.get("model_allow_internet", False))
    keep_disk = bool(settings.get("keep_disk", False))
    runs = 0

    def run_dynamic_analysis(
        prepare: str = "",
        args: list[str] | None = None,
        timeout: int = 60,
        allow_internet_access: bool = False,
    ) -> dict[str, Any]:
        nonlocal runs
        if runs >= max_runs:
            raise RuntimeError(f"Límite de intentos de análisis dinámico alcanzado ({max_runs}).")
        if allow_internet_access and not allow_internet:
            raise ValueError("Acceso a Internet no permitido.")

        runs += 1
        from dynamic.dynamic_controller import run_dynamic_analysis as _run_vm

        scenario = {"prepare": prepare, "args": list(args or []), "timeout": timeout}
        raw = _run_vm(
            old_bin, new_bin, project_name,
            scenario=scenario,
            allow_internet_access=allow_internet_access, keep_disk=keep_disk,
        )
        result_path = raw.get("old", {}).get("result_path")
        run_id = Path(result_path).parent.parent.name if result_path else f"run-{runs}"
        aux_tools.add_dynamic_run(run_id, {**raw, "scenario": {**scenario, "allow_internet_access": allow_internet_access}})
        trim = lambda v: {**v, **{s: "[omitido; usa read_dynamic_output/search_dynamic_output]" for s in aux_tools.DYNAMIC_STREAMS if len(v.get(s) or "") > MAX_INLINE}}
        return {"run_id": run_id, "attempts_used": runs, "attempts_remaining": max_runs - runs, "old": trim(raw["old"]), "new": trim(raw["new"])}

    return [get_run_dynamic_schema(allow_internet=allow_internet)], {"run_dynamic_analysis": run_dynamic_analysis}
