import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from GhidriffParser import ENGINES, parse_reports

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

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    parser = get_parser()

    GhidraDiffEngine.add_ghidra_args_to_parser(parser)

    default_args = parser.parse_args([str(old_path), str(new_path), "--engine", engine, "-sxs", "--bsim-full"])

    EngineClass = get_engine_classes()[engine]
    differ = EngineClass(
        args=default_args,
        verbose=True,
        bsim_full=True,
        decompiler_timeout=decompiler_timeout,
        engine_log_path=output_dir / f"{engine}.log",
    )

    project_location = output_dir / "ghidra_projects"
    symbols_path = output_dir / "symbols"
    gzfs_path = output_dir / "gzfs"
    ghidra_project_name = f"{project_name}-{old_path.name}-vs-{new_path.name}"

    differ.setup_project([old_path, new_path], project_location, ghidra_project_name, symbols_path, gzfs_path)

    try:
        differ.analyze_project()
        program_diff = differ.diff_bins(old_path, new_path)
        diff_name = f"{engine}-{old_path.stem}-{new_path.stem}.ghidriff"

        differ.dump_pdiff_to_path(
            diff_name,
            program_diff,
            output_dir,
            side_by_side=True,
            md_title=f"PatchLens-{engine}-{old_path.stem}-vs-{new_path.stem}.md"
        )
    finally:
        if differ.project is not None:
            differ.project.close()

    return output_dir / "json" / f"{diff_name}.json"





def find_report(output_dir, old_binary, new_binary):
    old_name = Path(old_binary).stem
    new_name = Path(new_binary).stem
    expected_report = Path(output_dir) / "json" / f"{old_name}-{new_name}.ghidriff.json"

    if expected_report.is_file():
        return expected_report

    raise FileNotFoundError(f"No se encontró el informe esperado {expected_report}")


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
    reports = {}
    project_dir = None
    for engine in args.engines:
        print(f"Analizando con {engine}...", flush=True)
        output_dir = run_ghidriff(args.old, args.new, args.project_name, engine, args.timeout)
        if project_dir is None:
            project_dir = output_dir
        reports[engine] = find_report(output_dir, args.old, args.new)

    # Flujo de salida normalizado para todos los motores
    result = parse_reports(reports)

    parsed_output = Path("resultados") / f"{args.project_name}.json"
    parsed_output.write_text(
        json.dumps(result, indent=4, ensure_ascii=False), encoding="utf-8"
    )
    
    print(f"Motores procesados: {', '.join(reports)}")
    print(f"Cambios agrupados: {len(result['changes'])}; alertas: {len(result['conflicts'])}")
    print(f"JSON normalizado: {parsed_output}")

    if args.model:
        from ghidriff.utils import sha1_file
        from AI import analyze_report, final_report
        from AIAdapters import create_adapter
        from model_tools.ghidra_session import session
        from model_tools.schema_tools import tools_schemas

        project_file = next(project_dir.rglob("*.gpr"))
        # Misma convención que Ghidriff para los nombres internos de los programas.
        programs = [f"/{path.name}-{sha1_file(path.resolve())[:6]}" for path in (args.old, args.new)]
        adapter = create_adapter(args.provider, args.model)
        try:
            session.open(project_file, *programs)
            run = analyze_report(result, adapter, tools_schemas, args.max_iterations)
        finally:
            session.close()
            adapter.client.close()
        output = parsed_output.with_suffix(".md")
        output.with_name(output.name + ".agent.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        output.write_text(final_report(run), encoding="utf-8")
        print(f"Informe IA: {output}; finalización: {run['stop_reason']}")

    return result


if __name__ == "__main__":
    main()
