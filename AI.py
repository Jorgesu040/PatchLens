"""Analyze an existing normalized Ghidriff JSON without rerunning Ghidra."""
import env_store
import argparse
from copy import deepcopy
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import URLError
import tiktoken

from AIAdapters import DEFAULT_OPENAI_BASE_URL, create_adapter, ResponsesAdapter
from ChatGPTAuth import ChatGPTSession
from model_tools import aux_tools
from model_tools.schema_tools.aux_tools_schemas import tools_schemas as aux_tools_schemas

INSTRUCTIONS = (Path(__file__).resolve().parent / "prompts" / "analysis.md").read_text(
    encoding="utf-8"
)
DEFAULT_INITIAL_TOKEN_THRESHOLD = 180_000
DEFAULT_DYNAMIC_TRACE_TOKEN_THRESHOLD = 25_000
DEFAULT_DYNAMIC_STDIO_CHAR_THRESHOLD = 4_000
REDUCED_MODE_NOTE = (
    "\n\n## Entrada reducida\n\n"
    "Parte del detalle estático (pseudocódigo completo, diffs, `matches` o metadatos extensos) "
    "se ha omitido de la entrada inicial para ajustarse al presupuesto de contexto. "
    "Llama a `get_change_code(change_id)` para consultar `old_code`, `new_code`, `diff` y `sources` "
    "(incluido `json_path` y `match_types`) del cambio que quieras investigar, y usa las herramientas "
    "de Ghidra para ampliar contexto.\n"
)
BUDGET_NOTE = (
    "\n\n## Presupuesto\n\n"
    "Dispones de un máximo de {max_iterations} iteraciones (respuestas del modelo); en cada una "
    "puedes hacer varias llamadas a herramientas. Si se agotan antes de la respuesta final, "
    "el análisis se detiene sin informe.\n"
)
REDUCED_DYNAMIC_NOTE = (
    "\n\n## Salida dinámica reducida\n\n"
    "Parte de las salidas dinámicas extensas (`trace`, `stdout` o `stderr`) se han omitido "
    "de la entrada inicial (se conserva `trace_summary` con la tabla `-C` de `strace`). "
    "Usa `search_dynamic_output(version, stream, query, limit)` para localizar syscalls o cadenas "
    "y `read_dynamic_output(version, stream, start_line, limit)` para leer rangos de líneas.\n"
)


@lru_cache(maxsize=1)
def _encoding():
    return tiktoken.get_encoding("o200k_base")


def _count_tokens(prompt: str, instructions: str, tools: list[dict]) -> int:
    text = instructions + prompt + (json.dumps(tools, ensure_ascii=False) if tools else "")
    return len(_encoding().encode(text))


def _extract_strace_summary(trace_text: str) -> str:
    """Extrae la tabla resumen final generada por `strace -C` si está presente."""
    lines = trace_text.splitlines()
    for index, line in enumerate(lines):
        if re.match(r"^%\s*time\s+seconds\s+", line):
            return "\n".join(lines[index:])
    return ""


def _reduce_dynamic_analysis(
    report: dict,
    *,
    force_strip_trace: bool = False,
    trace_token_threshold: int = DEFAULT_DYNAMIC_TRACE_TOKEN_THRESHOLD,
    stdio_char_threshold: int = DEFAULT_DYNAMIC_STDIO_CHAR_THRESHOLD,
) -> tuple[dict, bool]:
    """Omite trazas `strace` o stdout/stderr extensos en una copia del informe esquema 3.0."""
    dynamic = report.get("analyses", {}).get("dynamic_analysis")
    if not isinstance(dynamic, dict):
        return report, False

    reduced = deepcopy(report)
    reduced_dynamic = reduced["analyses"]["dynamic_analysis"]
    changed = False

    for side in ("old", "new"):
        variant = reduced_dynamic.get(side)
        if not isinstance(variant, dict):
            continue

        trace = variant.get("trace")
        if isinstance(trace, str) and trace:
            if force_strip_trace or len(_encoding().encode(trace)) >= trace_token_threshold:
                variant.pop("trace", None)
                variant["trace_omitted"] = True
                variant["trace_lines"] = len(trace.splitlines())
                variant["trace_summary"] = _extract_strace_summary(trace)
                changed = True

        for stream in ("stdout", "stderr"):
            text = variant.get(stream)
            if isinstance(text, str) and len(text) > stdio_char_threshold:
                variant.pop(stream, None)
                variant[f"{stream}_omitted"] = True
                variant[f"{stream}_chars"] = len(text)
                variant[f"{stream}_lines"] = len(text.splitlines())
                variant[f"{stream}_preview"] = text[:500]
                changed = True

    return (reduced if changed else report), changed


def _strip_change_code(report: dict, *, keep_diff: bool = True) -> dict:
    """Devuelve una copia sin old_function.code/new_function.code y opcionalmente sin `diff`."""
    reduced = deepcopy(report)
    for change in reduced["analyses"]["static_analysis"]["changes"]:
        for side in ("old_function", "new_function"):
            if isinstance(change.get(side), dict):
                change[side].pop("code", None)
        if not keep_diff:
            change.pop("diff", None)
    return reduced


def _omit_static_matches(report: dict) -> dict:
    """Omite la lista de `matches` dejando su conteo en `static_analysis`."""
    reduced = deepcopy(report)
    static = reduced["analyses"]["static_analysis"]
    matches = static.get("matches", [])
    if matches:
        static["matches"] = []
        static["matches_omitted"] = True
        static["matches_count"] = len(matches)
    return reduced


def _compact_static_changes(report: dict) -> dict:
    """Reduce cada cambio a un índice ligero (id, tipo, aspectos, nombres/direcciones y motores)."""
    reduced = deepcopy(report)
    static = reduced["analyses"]["static_analysis"]
    compact = []
    for change in static.get("changes", []):
        old_fn = change.get("old_function")
        new_fn = change.get("new_function")
        compact.append({
            "change_id": change["change_id"],
            "type": change.get("type"),
            "aspects": change.get("aspects", []),
            "old_function": {"name": old_fn.get("name"), "address": old_fn.get("address")} if isinstance(old_fn, dict) else None,
            "new_function": {"name": new_fn.get("name"), "address": new_fn.get("address")} if isinstance(new_fn, dict) else None,
            "engines": [source["analysis"] for source in change.get("sources", []) if "analysis" in source],
            "conflict_ids": change.get("conflict_ids", []),
        })
    static["changes"] = compact
    static["changes_compacted"] = True
    return reduced


def analyze_report(
    report,
    adapter: ResponsesAdapter,
    tools=[],
    max_iterations=6,
    initial_token_threshold: int | None = None,
    on_progress=lambda stage, msg: print(msg),
    tool_handlers: dict | None = None,
) -> dict:
    """Ejecutar el agente y devolver su historial y motivo de terminación."""
    threshold = DEFAULT_INITIAL_TOKEN_THRESHOLD if initial_token_threshold is None else initial_token_threshold
    working_report, dynamic_reduced = _reduce_dynamic_analysis(report, force_strip_trace=False)
    code_reduced = False

    def build_prompt_and_instructions() -> tuple[str, str]:
        inst = (
            INSTRUCTIONS
            + BUDGET_NOTE.format(max_iterations=max_iterations)
            + (REDUCED_DYNAMIC_NOTE if dynamic_reduced else "")
            + (REDUCED_MODE_NOTE if code_reduced else "")
        )
        return json.dumps(working_report, ensure_ascii=False), inst

    prompt, instructions = build_prompt_and_instructions()
    initial_tokens = _count_tokens(prompt, instructions, tools)

    if dynamic_reduced:
        on_progress(3, "Salida dinámica extensa omitida de la entrada inicial (consulta bajo demanda).")

    if initial_tokens >= threshold:
        # Cascada progresiva: conservar el máximo detalle posible bajo el umbral.
        working_report, extra_dynamic_reduced = _reduce_dynamic_analysis(
            working_report, force_strip_trace=True
        )
        dynamic_reduced = dynamic_reduced or extra_dynamic_reduced
        prompt, instructions = build_prompt_and_instructions()

        reduction_steps = (
            lambda r: _strip_change_code(r, keep_diff=True),
            _omit_static_matches,
            lambda r: _strip_change_code(r, keep_diff=False),
            _compact_static_changes,
        )
        for step in reduction_steps:
            if _count_tokens(prompt, instructions, tools) < threshold:
                break
            working_report = step(working_report)
            code_reduced = True
            prompt, instructions = build_prompt_and_instructions()

        final_tokens = _count_tokens(prompt, instructions, tools)
        on_progress(
            3,
            f"Entrada inicial reducida ({initial_tokens} -> {final_tokens} tokens; umbral {threshold}).",
        )

    aux_tools.load_report(report)
    try:
        loop_kwargs = {"tool_handlers": tool_handlers} if tool_handlers else {}
        run = adapter.agent_loop(
            prompt=prompt,
            instructions=instructions,
            tools=tools,
            max_iterations=max_iterations,
            on_progress=on_progress,
            **loop_kwargs,
        )
        metrics = aux_tools.get_assessment_metrics()
        dynamic_runs = aux_tools.get_dynamic_runs()
    finally:
        aux_tools.clear_report()
    run["instructions"] = instructions
    run["metrics"] = metrics
    if dynamic_runs:
        run["dynamic_runs"] = dynamic_runs
    return run


def final_report(run) -> str:
    """Mostrar el historial del agente. Y generar un informe Markdown
    """
    sections = ["# Registro del agente", f"Motivo de finalización: {run['stop_reason']}"]
    if run.get("error"):
        sections.append(f"Detalle del error: `{json.dumps(run['error'], ensure_ascii=False)}`")
    if run["stop_reason"] != "completed":
        sections.append("**Ejecución no completada. Este registro es parcial.**")
    for index, item in enumerate(run["history"], start=1):
        kind = item.get("type", "message")
        if kind == "message":
            title = f"{item['role']} | {item.get('phase') or 'mensaje'}"
            content = item["content"]

            if isinstance(content, str):
                text = content
            else:
                fields = {"output_text": "text", "refusal": "refusal"}
                text = "\n".join(part[fields[part["type"]]] for part in content)
        elif kind == "compaction":
            title = "Compactación de contexto"
            text = f"Compactación ({item.get('id')})"
        else:
            title = {
                "function_call": "Llamada a herramienta",
                "function_call_output": "Resultado de herramienta",
                "reasoning": "Razonamiento disponible en la API",
            }.get(kind, kind)

            text = json.dumps(item, ensure_ascii=False, indent=2)

        # Añadir extra backticks para evitar conflictos con el contenido del texto
        fence = "```"
        while fence in text:
            fence += "`"
        sections.append(f"## {index}. {title}\n\n{fence}\n{text}\n{fence}")

    if not run["history"]:
        sections.append("No hay pasos registrados.")

    return "\n\n".join(sections) + "\n"


def main():
    env_store.load_env()
    parser = argparse.ArgumentParser(description="Inferencia de PatchLens")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("login", "logout", "models", "analyze"):
        command = commands.add_parser(name)
        if name == "login":
            command.add_argument("--no-browser", action="store_true", help="Mostrar URL sin abrir navegador")
        if name in ("models", "analyze"):
            command.add_argument("--provider", choices=("chatgpt", "api-key"), required=True)
        if name == "analyze":
            command.add_argument("report", type=Path)
            command.add_argument("--model", required=True, help="Modelo disponible para la credencial seleccionada")
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--max-iterations", type=int, default=6)
            command.add_argument(
                "--context-threshold",
                type=int,
                default=DEFAULT_INITIAL_TOKEN_THRESHOLD,
                help="Umbral de tokens para reducir el JSON inicial (por defecto: 180000)",
            )
    args = parser.parse_args()
    session = ChatGPTSession()
    if args.command == "login":
        session.login(open_browser=not args.no_browser)
        print("Sesión de ChatGPT guardada.")
    elif args.command == "logout":
        session.logout()
        print("Sesión cerrada.")
    elif args.command == "models":
        from openai import OpenAI
        credential = session.access_token() if args.provider == "chatgpt" else os.environ.get("OPENAI_API_KEY")
        if not credential:
            raise ValueError("Configura OPENAI_API_KEY.")
        url = DEFAULT_OPENAI_BASE_URL if args.provider == "chatgpt" else (os.environ.get("OPENAI_BASE_URL") or "").strip()
        with OpenAI(api_key=credential, timeout=30, max_retries=0, **({"base_url": url} if url else {})) as client:
            # ChatGPT's catalog uses 'models', while Platform uses 'data'.
            catalog = client.get("/models", cast_to=dict)
            for model in catalog.get("models", catalog.get("data", [])):
                model_id = model.get("slug") or model.get("id")
                if model_id and model.get("visibility", "list") == "list":
                    print(model_id)
    else:
        run_path = args.output.with_name(args.output.name + ".agent.json")
        if args.report.resolve() in (args.output.resolve(), run_path.resolve()):
            raise ValueError("Las salidas no pueden sobrescribir el JSON de entrada.")
        report = json.loads(args.report.read_text(encoding="utf-8"))
        adapter = create_adapter(args.provider, args.model, session)
        result = analyze_report(
            report,
            adapter,
            tools=aux_tools_schemas,
            max_iterations=args.max_iterations,
            initial_token_threshold=args.context_threshold,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        run_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Ejecución del agente: {run_path}")
        args.output.write_text(final_report(result), encoding="utf-8")
        print(f"Informe IA: {args.output}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, TimeoutError, URLError) as error:
        # Do not print OAuth HTTP response bodies or credentials.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
