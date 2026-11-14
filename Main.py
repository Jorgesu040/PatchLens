import argparse
import json
import logging
from pathlib import Path

from GhidriffParser import ENGINES, parse_reports
from utils.ProgressLogHandler import ProgressLogHandler

from ghidriff import get_engine_classes, get_parser, GhidraDiffEngine



def run_ghidriff(
        old_binary: Path, 
        new_binary: Path, 
        project_name: str, 
        engine="VersionTrackingDiff", 
        decompiler_timeout: int = 300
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
        raise ValueError("El tiempo límite debe ser positivo")

    output_dir = (Path("proyectos") / project_name).resolve()
    logs_dir = output_dir / "logs"
    json_ghidriff_dir = output_dir / "json" / "ghidriff"
    logs_dir.mkdir(parents=True, exist_ok=True)
    json_ghidriff_dir.mkdir(parents=True, exist_ok=True)

    parser = get_parser()

    GhidraDiffEngine.add_ghidra_args_to_parser(parser)

    default_args = parser.parse_args([str(old_path), str(new_path), "--engine", engine, "--sxs", "--bsim-full"])

    EngineClass = get_engine_classes()[engine]
    differ = EngineClass(
        args=default_args,
        verbose=True,
        bsim_full=True,
        decompiler_timeout=decompiler_timeout,
        engine_log_path=logs_dir / f"{engine}.log",
    )

    symbols_path = output_dir / "ghidra" / "symbols"
    gzfs_path = output_dir / "ghidra" / "gzfs"

    differ.setup_project([old_path, new_path], output_dir, "ghidra", symbols_path, gzfs_path)

    try:
        differ.analyze_project()
        program_diff = differ.diff_bins(old_path, new_path)
        pdiff = differ.minimise_pdiff(program_diff)

        json_path = json_ghidriff_dir / f"{engine}.ghidriff.json"
        json_path.write_text(json.dumps(pdiff, indent=2, ensure_ascii=False), encoding="utf-8")
    finally:
        if differ.project is not None:
            differ.project.close()

    return json_path


def run_pipeline(
        engines: list[str], 
        old: Path, 
        new: Path, 
        project_name: str, 
        timeout: int, 
        model: str | None = None, 
        provider: str = "chatgpt", 
        max_iterations: int = 6,
        on_progress = None
    ) -> dict:
    
    reports = {}
    output_dir = (Path("proyectos") / project_name).resolve()

    if on_progress:
        on_progress(0, f"Importando y analizando binarios {old} y {new} con motores: {', '.join(engines)}")

    ghidriff_logger = logging.getLogger("ghidriff")
    log_handler = ProgressLogHandler(lambda msg: on_progress(1, msg)) if on_progress else None
    if log_handler:
        ghidriff_logger.addHandler(log_handler)

    try:
        for engine in engines:   
            if on_progress:
                on_progress(1, f"Ejecutando motor {engine}...")
            reports[engine] = run_ghidriff(old, new, project_name, engine, timeout)
    finally:
        if log_handler:
            ghidriff_logger.removeHandler(log_handler)

    # Flujo de salida normalizado para todos los motores
    result = parse_reports(reports)

    parsed_output = output_dir / "json" / "patchlens" / "normalized.json"
    parsed_output.parent.mkdir(parents=True, exist_ok=True)
    parsed_output.write_text(
        json.dumps(result, indent=4, ensure_ascii=False), encoding="utf-8"
    )
    
    if on_progress:
        on_progress(2, f"Resultados normalizados guardados en {parsed_output}")
        on_progress(2, f"Cambios agrupados: {len(result['changes'])}; alertas: {len(result['conflicts'])}")


    ## Si no se especifica un modelo, no se ejecuta la parte de IA
    if model:
        from ghidriff.utils import sha1_file
        from AI import analyze_report, final_report
        from AIAdapters import create_adapter
        from model_tools.ghidra_session import session
        from model_tools.schema_tools import tools_schemas

        if on_progress:
            on_progress(3, f"Iniciando investigación del agente con {model}...")

        ghidra_project_file = output_dir / "ghidra" / "ghidra.gpr"
        programs = [f"/{path.name}-{sha1_file(path.resolve())[:6]}" for path in (old, new)]
        adapter = create_adapter(provider, model)
        try:
            session.open(ghidra_project_file, *programs)
            run = analyze_report(result, adapter, tools_schemas, max_iterations)
        finally:
            session.close()
            adapter.client.close()
        report_md = output_dir / "agent" / "report.md"
        agent_history_json = output_dir / "agent" / "history" / "agent_run.json"
        report_md.parent.mkdir(parents=True, exist_ok=True)
        agent_history_json.parent.mkdir(parents=True, exist_ok=True)
        agent_history_json.write_text(
            json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        report_md.write_text(final_report(run), encoding="utf-8")
        if on_progress:
            on_progress(4, f"Informe IA: {report_md}; finalización: {run['stop_reason']}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Compara binarios con varios motores y normaliza sus resultados.")
    parser.add_argument("old", type=Path, help="Ruta al binario antiguo")
    parser.add_argument("new", type=Path, help="Ruta al binario nuevo")
    parser.add_argument("--project-name", required=True, help="Nombre del proyecto y del JSON de salida")
    parser.add_argument("--engines", nargs="+", choices=ENGINES, default=list(ENGINES))
    parser.add_argument("--timeout", type=int, default=1800, help="Segundos máximos por motor")
    parser.add_argument("--model", help="Modelo para continuar con la investigación del agente")
    parser.add_argument("--provider", choices=("chatgpt", "api-key"), default="chatgpt")
    parser.add_argument("--max-iterations", type=int, default=6)
    args = parser.parse_args()

    if len(set(args.engines)) != len(args.engines):
        parser.error("Se han encontrado valores repetidos en --engines")
    if args.timeout <= 0:
        parser.error("--timeout debe ser positivo")
    
    return run_pipeline(
        args.engines,
        args.old,
        args.new,
        args.project_name,
        args.timeout,
        args.model,
        args.provider,
        args.max_iterations,
    )

if __name__ == "__main__":
    main()
