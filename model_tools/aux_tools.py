"""Cálculos auxiliares y consultas de solo lectura sobre el informe para el agente."""

import ast
import math
import operator
from typing import Any

BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
}
UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Invert: operator.invert,
}
MAX_EXPRESSION_LENGTH = 1024
MAX_SHIFT = 4096
DYNAMIC_STREAMS = ("trace", "stdout", "stderr")
MAX_DYNAMIC_READ_LINES = 200
MAX_DYNAMIC_SEARCH_MATCHES = 100
METRIC_TONES = ("safe", "info", "warning", "danger", "neutral")
MAX_ASSESSMENT_METRICS = 6

_report_changes: dict[str, dict[str, Any]] | None = None
_dynamic_runs: dict[str, dict[str, Any]] = {}
_assessment_metrics: list[dict[str, Any]] = []


def load_report(report: dict[str, Any]) -> None:
    """Indexa los cambios y la salida dinámica del informe normalizado en solo lectura."""
    global _report_changes, _dynamic_runs, _assessment_metrics
    analyses = report["analyses"]
    _report_changes = {
        change["change_id"]: change
        for change in analyses["static_analysis"]["changes"]
    }
    dynamic = analyses.get("dynamic_analysis")
    _dynamic_runs = ({"initial": dynamic} if isinstance(dynamic, dict) else {}) | dict(
        analyses.get("dynamic_runs") or {}
    )
    _assessment_metrics = []


def add_dynamic_run(run_id: str, dynamic: dict[str, dict[str, Any]]) -> None:
    """Registra en memoria una nueva ejecución dinámica sin sobrescribir las previas."""
    _dynamic_runs[run_id] = dynamic


def get_dynamic_runs() -> dict[str, dict[str, Any]]:
    """Devuelve las ejecuciones dinámicas registradas por el agente (excluyendo `initial`)."""
    return {run_id: run for run_id, run in _dynamic_runs.items() if run_id != "initial"}


def list_dynamic_runs() -> list[dict[str, Any]]:
    """Lista los runs dinámicos disponibles en memoria con su estado y código de salida."""
    return [
        {
            "run_id": run_id,
            "old_status": run.get("old", {}).get("status"),
            "old_exit_code": run.get("old", {}).get("exit_code"),
            "new_status": run.get("new", {}).get("status"),
            "new_exit_code": run.get("new", {}).get("exit_code"),
        }
        for run_id, run in _dynamic_runs.items()
    ]


def clear_report() -> None:
    """Libera el informe normalizado cargado en memoria."""
    global _report_changes, _dynamic_runs, _assessment_metrics
    _report_changes = None
    _dynamic_runs = {}
    _assessment_metrics = []


def get_assessment_metrics() -> list[dict[str, Any]]:
    """Devuelve una copia de las métricas de valoración registradas en esta ejecución."""
    return [dict(metric) for metric in _assessment_metrics]


def set_assessment_metrics(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """Registra entre 1 y 6 métricas de valoración estructuradas para la cabecera del informe."""
    global _assessment_metrics
    if not isinstance(metrics, list) or not 1 <= len(metrics) <= MAX_ASSESSMENT_METRICS:
        raise ValueError(f"metrics debe contener entre 1 y {MAX_ASSESSMENT_METRICS} elementos.")

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in metrics:
        if not isinstance(item, dict):
            raise ValueError("Cada métrica debe ser un objeto JSON.")
        metric_id = str(item.get("id", "")).strip()
        label = str(item.get("label", "")).strip()
        level = str(item.get("level", "")).strip()
        tone = item.get("tone")
        headline = str(item.get("headline", "")).strip()
        summary = str(item.get("summary", "")).strip()
        evidence = str(item.get("evidence", "")).strip()
        score = item.get("score")

        if not metric_id or metric_id in seen_ids:
            raise ValueError(f"id de métrica vacío o duplicado: {metric_id!r}.")
        if not label or not level or not headline or not summary:
            raise ValueError(f"Métrica {metric_id!r} incompleta: label, level, headline y summary son obligatorios.")
        if tone not in METRIC_TONES:
            raise ValueError(f"tone no válido para {metric_id!r}: {tone!r}.")
        if score is not None and (type(score) is not int or not 0 <= score <= 100):
            raise ValueError(f"score para {metric_id!r} debe ser un entero entre 0 y 100 o null.")

        seen_ids.add(metric_id)
        normalized.append({
            "id": metric_id,
            "label": label,
            "score": score,
            "level": level,
            "tone": tone,
            "headline": headline,
            "summary": summary,
            "evidence": evidence,
        })

    _assessment_metrics = normalized
    return {"saved": len(normalized), "metrics": [dict(metric) for metric in normalized]}


def get_change_code(change_id: str) -> dict[str, Any]:
    """Devuelve old_code, new_code, diff y sources de un cambio del informe original."""
    if _report_changes is None:
        raise RuntimeError("No hay ningún informe normalizado cargado.")
    if change_id not in _report_changes:
        raise ValueError(f"No se encontró el cambio: {change_id}")

    change = _report_changes[change_id]
    old_fn = change.get("old_function")
    new_fn = change.get("new_function")
    return {
        "change_id": change_id,
        "old_code": old_fn.get("code") if old_fn else None,
        "new_code": new_fn.get("code") if new_fn else None,
        "diff": change.get("diff"),
        "sources": change.get("sources", []),
    }


def _get_dynamic_stream_lines(version: str, stream: str, run: str | None = None) -> tuple[str, list[str]]:
    if _report_changes is None and not _dynamic_runs:
        raise RuntimeError("No hay ningún informe normalizado cargado.")
    if not _dynamic_runs:
        raise ValueError("El informe cargado no contiene resultados de análisis dinámico.")
    run_id = run or list(_dynamic_runs)[-1]
    if run_id not in _dynamic_runs:
        raise ValueError(f"Run no válido: {run_id!r}. Disponibles: {list(_dynamic_runs)}.")
    dynamic = _dynamic_runs[run_id]
    if version not in ("old", "new") or version not in dynamic:
        raise ValueError(f"Versión no válida: {version!r}. Usa 'old' o 'new'.")
    if stream not in DYNAMIC_STREAMS:
        raise ValueError(f"Stream no válido: {stream!r}. Usa 'trace', 'stdout' o 'stderr'.")
    return run_id, (dynamic[version].get(stream) or "").splitlines()


def read_dynamic_output(
    version: str,
    stream: str,
    start_line: int = 1,
    limit: int = 150,
    run: str | None = None,
) -> dict[str, Any]:
    """Lee un rango acotado de líneas (1-indexado) de trace, stdout o stderr de la VM."""
    if start_line < 1 or not 1 <= limit <= MAX_DYNAMIC_READ_LINES:
        raise ValueError(f"start_line debe ser >= 1 y limit entre 1 y {MAX_DYNAMIC_READ_LINES}.")

    run_id, lines = _get_dynamic_stream_lines(version, stream, run)
    selected = lines[start_line - 1 : start_line - 1 + limit]
    end_line = start_line + len(selected) - 1
    return {
        "run": run_id,
        "version": version,
        "stream": stream,
        "total_lines": len(lines),
        "start_line": start_line,
        "end_line": end_line,
        "truncated": end_line < len(lines),
        "content": "\n".join(selected),
    }


def search_dynamic_output(
    version: str,
    stream: str,
    query: str,
    limit: int = 50,
    run: str | None = None,
) -> dict[str, Any]:
    """Busca líneas que contengan `query` (sin distinguir mayúsculas) en trace, stdout o stderr."""
    if not query.strip() or not 1 <= limit <= MAX_DYNAMIC_SEARCH_MATCHES:
        raise ValueError(f"query no puede estar vacía y limit debe estar entre 1 y {MAX_DYNAMIC_SEARCH_MATCHES}.")

    run_id, lines = _get_dynamic_stream_lines(version, stream, run)
    needle = query.lower()
    matches: list[dict[str, Any]] = []
    total_matches = 0

    for line_no, line in enumerate(lines, start=1):
        if needle in line.lower():
            total_matches += 1
            if len(matches) < limit:
                matches.append({"line": line_no, "text": line})

    return {
        "run": run_id,
        "version": version,
        "stream": stream,
        "query": query,
        "total_lines": len(lines),
        "match_count": total_matches,
        "truncated": total_matches > limit,
        "matches": matches,
    }


def _eval_node(node: ast.AST) -> int | float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
    elif isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPS:
        value = UNARY_OPS[type(node.op)](_eval_node(node.operand))
    elif isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, (ast.LShift, ast.RShift)) and (
            type(right) is not int or not 0 <= right <= MAX_SHIFT
        ):
            raise ValueError(f"El desplazamiento debe ser un entero entre 0 y {MAX_SHIFT}.")
        value = BINARY_OPS[type(node.op)](left, right)
    else:
        raise ValueError("Solo se admiten números, paréntesis y operadores aritméticos o de bits.")

    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("El resultado no es un número finito.")
    elif value.bit_length() > MAX_SHIFT:
        raise ValueError(f"El resultado supera {MAX_SHIFT} bits.")
    return value


def evaluate_expression(expression: str) -> dict[str, str | int | float | None]:
    """Evalúa aritmética y operaciones de bits, sin nombres ni llamadas.

    Acepta literales decimales, hexadecimales (0x...) y binarios (0b...).
    Devuelve el resultado numérico y su representación hexadecimal si es entero.
    No simula desbordamientos ni tipos C de tamaño fijo.
    """
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ValueError(f"La expresión supera {MAX_EXPRESSION_LENGTH} caracteres.")

    tree = ast.parse(expression.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError("La expresión supera 128 nodos.")
    result = _eval_node(tree.body)
    return {
        "expression": expression,
        "result": result,
        "hex": hex(result) if type(result) is int else None,
    }
