import argparse
import env_store
import hashlib
import json
import logging
from pathlib import Path
import shutil
from typing import Any

from GhidriffParser import ENGINES, parse_reports
from dynamic.dynamic_controller import run_dynamic_analysis
from utils.ProgressLogHandler import ProgressLogHandler

from ghidriff import get_engine_classes, get_parser, GhidraDiffEngine



def _sha256_file(path: Path) -> str:
    """Calcula el resumen SHA-256 hexadecimal de un archivo en disco."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def parse_base_address(value: int | str | None) -> int | None:
    """Convierte una dirección base decimal o hexadecimal (ej. '0x400000') en entero no negativo."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("La dirección base debe ser un entero o cadena hexadecimal/decimal")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        try:
            if raw.lower().startswith("0x") or any(ch in "abcdefABCDEF" for ch in raw):
                parsed = int(raw, 16)
            else:
                parsed = int(raw, 10)
        except ValueError as exc:
            raise ValueError(
                f"Dirección base inválida: '{value}'. Usa un valor hexadecimal (ej. 0x400000) o decimal."
            ) from exc
    else:
        raise ValueError("La dirección base debe ser un entero o cadena hexadecimal/decimal")

    if parsed < 0:
        raise ValueError("La dirección base no puede ser negativa")
    return parsed


def run_ghidriff(
        old_binary: Path, 
        new_binary: Path, 
        project_name: str, 
        engine="VersionTrackingDiff", 
        decompiler_timeout: int = 60,
        bsim: bool = True,
        bsim_full: bool = True,
        force_diff: bool = False,
        min_func_len: int = 10,
        base_address: int | str | None = None,
        no_symbols: bool = False,
    ) -> Path:
    """Ejecuta un motor de Ghidriff en proceso reutilizando el mismo proyecto Ghidra (.gpr)."""

    old_path = Path(old_binary).resolve()
    new_path = Path(new_binary).resolve()
    
    for path in (old_path, new_path):
        if not path.is_file():
            raise FileNotFoundError(f"No existe el binario: {path}")
        
    if engine not in ENGINES:
        raise ValueError(f"Motor desconocido: {engine}")

    if decompiler_timeout <= 0:
        raise ValueError("El tiempo límite del descompilador debe ser positivo")

    if min_func_len <= 0:
        raise ValueError("La longitud mínima de función debe ser positiva")

    parsed_base_address = parse_base_address(base_address)
    effective_bsim_full = bool(bsim and bsim_full)

    output_dir = (Path("proyectos") / project_name).resolve()
    logs_dir = output_dir / "logs"
    json_ghidriff_dir = output_dir / "json" / "ghidriff"
    logs_dir.mkdir(parents=True, exist_ok=True)
    json_ghidriff_dir.mkdir(parents=True, exist_ok=True)

    parser = get_parser()

    GhidraDiffEngine.add_ghidra_args_to_parser(parser)

    cli_args = [
        str(old_path),
        str(new_path),
        "--engine",
        engine,
        "--threaded",
        "--bsim" if bsim else "--no-bsim",
        "--bsim-full" if effective_bsim_full else "--no-bsim-full",
        "--min-func-len",
        str(min_func_len),
        "--decompiler-timeout",
        str(decompiler_timeout),
    ]
    if force_diff:
        cli_args.append("--force-diff")
    if no_symbols:
        cli_args.append("--no-symbols")
    if parsed_base_address is not None:
        cli_args.extend(["--base-address", hex(parsed_base_address)])

    default_args = parser.parse_args(cli_args)

    EngineClass = get_engine_classes()[engine]
    engine_kwargs: dict[str, Any] = {
        "args": default_args,
        "verbose": True,
        "threaded": True,
        "bsim": bsim,
        "bsim_full": effective_bsim_full,
        "force_diff": force_diff,
        "min_func_len": min_func_len,
        "no_symbols": no_symbols,
        "decompiler_timeout": decompiler_timeout,
        "engine_log_path": logs_dir / f"{engine}.log",
    }
    if parsed_base_address is not None:
        engine_kwargs["base_address"] = parsed_base_address
    differ = EngineClass(**engine_kwargs)

    symbols_path = output_dir / "ghidra" / "symbols"
    gzfs_path = output_dir / "ghidra" / "gzfs"

    differ.setup_project([old_path, new_path], output_dir, "ghidra", symbols_path, gzfs_path)

    try:
        differ.analyze_project()
        program_diff = differ.diff_bins(old_path, new_path)
        pdiff = differ.minimise_pdiff(program_diff)

        json_path = json_ghidriff_dir / f"{engine}.ghidriff.json"
        json_path.write_text(
            json.dumps(pdiff, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    finally:
        if differ.project is not None:
            differ.project.close()

    return json_path


def run_pipeline(
        engines: list[str], 
        old: Path, 
        new: Path, 
        project_name: str, 
        decompiler_timeout: int = 60,
        bsim: bool = True,
        bsim_full: bool = True,
        force_diff: bool = False,
        min_func_len: int = 10,
        base_address: int | str | None = None,
        no_symbols: bool = False,
        dynamic_analysis_settings: dict[str, Any] | None = None,
        model: str | None = None, 
        provider: str = "chatgpt", 
        max_iterations: int = 6,
        context_threshold: int | None = None,
        on_progress = lambda stage, msg: print(msg),
    ) -> dict:
    
    reports = {}
    output_dir = (Path("proyectos") / project_name).resolve()

    if old.is_file() and new.is_file():
        old_sha256 = _sha256_file(old)
        new_sha256 = _sha256_file(new)
        if not force_diff and old_sha256 == new_sha256:
            raise ValueError(
                f"Los dos binarios son idénticos (mismo SHA-256: {old_sha256}). "
                "Usa --force-diff para ejecutar el análisis igualmente."
            )
        if old.name == new.name:
            staged_old = output_dir / "binaries" / "old" / f"old_{old.name}"
            staged_new = output_dir / "binaries" / "new" / f"new_{new.name}"
            staged_old.parent.mkdir(parents=True, exist_ok=True)
            staged_new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, staged_old)
            shutil.copy2(new, staged_new)
            old, new = staged_old, staged_new

    on_progress(0, f"Importando y analizando binarios {old} y {new} con motores: {', '.join(engines)}")

    ghidriff_logger = logging.getLogger("ghidriff")
    log_handler = ProgressLogHandler(lambda msg: on_progress(1, msg))
    ghidriff_logger.addHandler(log_handler)

    try:
        for engine in engines:   
            on_progress(1, f"Ejecutando motor {engine}...")
            ghidriff_kwargs: dict[str, Any] = {
                "bsim": bsim,
                "bsim_full": bsim_full,
                "force_diff": force_diff,
                "min_func_len": min_func_len,
                "no_symbols": no_symbols,
            }
            if base_address is not None:
                ghidriff_kwargs["base_address"] = base_address
            reports[engine] = run_ghidriff(
                old,
                new,
                project_name,
                engine,
                decompiler_timeout,
                **ghidriff_kwargs,
            )
    finally:
        ghidriff_logger.removeHandler(log_handler)

    # Flujo de salida normalizado para todos los motores (esquema 3.0)
    result = parse_reports(reports)
    static_analysis = result["analyses"]["static_analysis"]

    parsed_output = output_dir / "json" / "patchlens" / "normalized.json"
    parsed_output.parent.mkdir(parents=True, exist_ok=True)
    parsed_output.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    
    on_progress(2, f"Resultados normalizados guardados en {parsed_output}")
    on_progress(
        2,
        f"Cambios agrupados: {len(static_analysis['changes'])}; "
        f"alertas: {len(static_analysis['conflicts'])}",
    )

    if dynamic_analysis_settings and dynamic_analysis_settings.get("enabled", False):
        on_progress(2, "Iniciando análisis dinámico...")
        scenario = dict(dynamic_analysis_settings.get("scenario") or {})
        if "timeout" in dynamic_analysis_settings and "timeout" not in scenario:
            scenario["timeout"] = dynamic_analysis_settings["timeout"]

        dynamic_result = run_dynamic_analysis(
            old,
            new,
            project_name,
            scenario=scenario,
            allow_internet_access=dynamic_analysis_settings.get("allow_internet_access", False),
            keep_disk=dynamic_analysis_settings.get("keep_disk", False),
        )

        result["analyses"].update({"dynamic_analysis": dynamic_result})
        parsed_output.write_text(
            json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        on_progress(
            2,
            f"Análisis dinámico completado (old={dynamic_result['old'].get('status', 'desconocido')}, "
            f"new={dynamic_result['new'].get('status', 'desconocido')})",
        )
        

        

    ## Si no se especifica un modelo, no se ejecuta la parte de IA
    if model:
        from ghidriff.utils import sha1_file
        from AI import analyze_report, final_report
        from AIAdapters import create_adapter
        from model_tools.dynamic_tools import create_dynamic_runner
        from model_tools.ghidra_session import session
        from model_tools.schema_tools import tools_schemas

        on_progress(3, f"Iniciando investigación del agente con {model}...")

        ghidra_project_file = output_dir / "ghidra" / "ghidra.gpr"
        programs = [f"/{path.name}-{sha1_file(path.resolve())[:6]}" for path in (old, new)]
        adapter = create_adapter(provider, model)
        extra_tools, tool_handlers = create_dynamic_runner(old, new, project_name, dynamic_analysis_settings)
        try:
            session.open(ghidra_project_file, *programs)
            run = analyze_report(
                result,
                adapter,
                [*tools_schemas, *extra_tools],
                max_iterations,
                initial_token_threshold=context_threshold,
                on_progress=on_progress,
                tool_handlers=tool_handlers,
            )
        finally:
            session.close()
            adapter.client.close()
        dynamic_runs = run.pop("dynamic_runs", None)
        if dynamic_runs:
            result["analyses"]["dynamic_runs"] = dynamic_runs
            parsed_output.write_text(
                json.dumps(result, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
            )
        report_md = output_dir / "agent" / "report.md"
        agent_history_json = output_dir / "agent" / "history" / "agent_run.json"
        report_md.parent.mkdir(parents=True, exist_ok=True)
        agent_history_json.parent.mkdir(parents=True, exist_ok=True)
        agent_history_json.write_text(
            json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        report_md.write_text(final_report(run), encoding="utf-8")
        on_progress(4, f"Informe IA: {report_md}; finalización: {run['stop_reason']}")
    return result


def main():
    env_store.load_env()
    parser = argparse.ArgumentParser(description="Compara binarios con varios motores y normaliza sus resultados.")
    parser.add_argument("old", type=Path, help="Ruta al binario antiguo")
    parser.add_argument("new", type=Path, help="Ruta al binario nuevo")
    parser.add_argument("--project-name", required=True, help="Nombre del proyecto y del JSON de salida")
    parser.add_argument("--engines", nargs="+", choices=ENGINES, default=list(ENGINES))
    parser.add_argument("--decompiler-timeout", type=int, default=60, help="Segundos máximos de descompilación por función")
    parser.add_argument("--bsim", action=argparse.BooleanOptionalAction, default=True, help="Activar correlación BSIM en VersionTrackingDiff")
    parser.add_argument("--bsim-full", action=argparse.BooleanOptionalAction, default=True, help="Usar correlación BSIM completa (por defecto activada)")
    parser.add_argument("--force-diff", action="store_true", help="Forzar diff omitiendo comprobación de SHA-256 idéntico y discrepancias de símbolos o arquitectura")
    parser.add_argument("--min-func-len", type=int, default=10, help="Longitud mínima de función para correlacionar")
    parser.add_argument("--ba", "--base-address", dest="base_address", default=None, help="Dirección base para ambos binarios (ej. 0x400000 o 4194304)")
    parser.add_argument("--no-symbols", action="store_true", help="Desactivar resolución de símbolos durante el análisis")
    parser.add_argument("--model", help="Modelo para continuar con la investigación del agente")
    parser.add_argument("--provider", choices=("chatgpt", "api-key"), default="chatgpt")
    parser.add_argument("--max-iterations", type=int, default=6)
    parser.add_argument("--context-threshold", type=int, default=None, help="Umbral de tokens para reducir el JSON inicial")
    args = parser.parse_args()

    if len(set(args.engines)) != len(args.engines):
        parser.error("Se han encontrado valores repetidos en --engines")
    if args.decompiler_timeout <= 0:
        parser.error("--decompiler-timeout debe ser positivo")
    if args.min_func_len <= 0:
        parser.error("--min-func-len debe ser positivo")
    try:
        parsed_base_address = parse_base_address(args.base_address)
    except ValueError as exc:
        parser.error(str(exc))
    if args.context_threshold is not None and args.context_threshold <= 0:
        parser.error("--context-threshold debe ser positivo")
    if not args.force_diff and args.old.is_file() and args.new.is_file():
        old_sha256 = _sha256_file(args.old)
        if old_sha256 == _sha256_file(args.new):
            parser.error(
                f"Los dos binarios son idénticos (mismo SHA-256: {old_sha256}). "
                "Usa --force-diff para ejecutar el análisis igualmente."
            )
    
    pipeline_kwargs: dict[str, Any] = {
        "decompiler_timeout": args.decompiler_timeout,
        "bsim": args.bsim,
        "bsim_full": args.bsim_full,
        "force_diff": args.force_diff,
        "min_func_len": args.min_func_len,
        "no_symbols": args.no_symbols,
        "model": args.model,
        "provider": args.provider,
        "max_iterations": args.max_iterations,
        "context_threshold": args.context_threshold,
    }
    if parsed_base_address is not None:
        pipeline_kwargs["base_address"] = parsed_base_address

    return run_pipeline(
        args.engines,
        args.old,
        args.new,
        args.project_name,
        **pipeline_kwargs,
    )

if __name__ == "__main__":
    main()
