"""Controlador de análisis (/api/analyses/*)"""

import hashlib
import json
from pathlib import Path
import threading
import time

from fastapi import BackgroundTasks, HTTPException, Response, UploadFile
from backend.models.analysis_model import analysis_model
from backend.schemas.analyses_schema import ChatRequest
from ghidriff.utils import sha1_file

from AI import INSTRUCTIONS
from AIAdapters import create_adapter
from GhidriffParser import ENGINES
from model_tools import aux_tools
from model_tools.dynamic_tools import create_dynamic_runner
from model_tools.ghidra_session import session
from model_tools.schema_tools import tools_schemas
from Main import parse_base_address, run_pipeline


_execution_lock = threading.Lock()


def run_analysis_pipeline(project_name: str, _lock_acquired: bool = False) -> None:
    """Tarea que corre en segundo plano (BackgroundTasks) al crear un análisis."""
    if not _lock_acquired:
        _execution_lock.acquire()
    record = analysis_model.get_project_metadata(project_name)
    config = record["config"]

    try:
        pipeline_kwargs = {
            "engines": config["engines"],
            "old": Path(record["paths"]["old"]),
            "new": Path(record["paths"]["new"]),
            "project_name": project_name,
            "decompiler_timeout": config.get("decompilerTimeout", config.get("timeout", 60)),
            "bsim": config.get("bsim", True),
            "bsim_full": config.get("bsimFull", True),
            "force_diff": config.get("forceDiff", False),
            "min_func_len": config.get("minFuncLen", 10),
            "no_symbols": config.get("noSymbols", False),
            "dynamic_analysis_settings": config.get("dynamicAnalysis"),
            "model": config["model"],
            "provider": config["provider"],
            "max_iterations": config["maxIterations"],
            "context_threshold": config.get("contextThreshold"),
            "on_progress": lambda stage, text: analysis_model.append_log(
                project_name, text, stage=stage
            ),
        }
        if config.get("baseAddress") is not None:
            pipeline_kwargs["base_address"] = config["baseAddress"]
        result = run_pipeline(**pipeline_kwargs)

        agent_path = Path(record["paths"]["agentJson"])
        if agent_path.is_file():
            agent_data = json.loads(agent_path.read_text(encoding="utf-8"))
            stop_reason = agent_data["stop_reason"]
            messages = analysis_model.extract_messages(agent_data["history"])
        else:
            stop_reason = "completed"
            messages = []

        status = (
            "complete" if stop_reason == "completed"
            else "error" if stop_reason in ("api_error", "model_error")
            else "stopped"
        )
        static_analysis = result["analyses"]["static_analysis"]

        analysis_model.update(
            project_name,
            status=status,
            stage=4,
            stopReason=stop_reason,
            endedAt=int(time.time() * 1000),
            summary={
                "changes": len(static_analysis["changes"]),
                "matches": len(static_analysis["matches"]),
                "conflicts": len(static_analysis["conflicts"]),
            },
            messages=messages,
        )
    except Exception as error:
        analysis_model.append_log(project_name, f"Error: {error}")
        analysis_model.update(
            project_name,
            status="error",
            endedAt=int(time.time() * 1000),
        )
    finally:
        _execution_lock.release()


def list_analyses_controller() -> list[dict]:
    """Lista todos los análisis guardados (GET /api/analyses)."""
    return analysis_model.list_all()


async def create_analysis_controller(
    background_tasks: BackgroundTasks,
    old: UploadFile,
    new: UploadFile,
    project_name: str | None,
    engines: list[str],
    provider: str,
    model: str | None,
    max_iterations: int,
    decompiler_timeout: int = 60,
    bsim: bool = True,
    bsim_full: bool = True,
    force_diff: bool = False,
    min_func_len: int = 10,
    base_address: int | str | None = None,
    no_symbols: bool = False,
    context_threshold: int = 180000,
    dynamic_analysis: dict | None = None,
) -> dict:
    """Crea un nuevo análisis y lanza `run_analysis_pipeline` en segundo plano (POST /api/analyses)."""
    old_bytes = await old.read()
    new_bytes = await new.read()

    if not old_bytes or not new_bytes:
        raise HTTPException(status_code=400, detail="Archivos binarios vacíos.")

    old_sha256 = hashlib.sha256(old_bytes).hexdigest()
    new_sha256 = hashlib.sha256(new_bytes).hexdigest()
    if not force_diff and old_sha256 == new_sha256:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Los dos binarios son idénticos (mismo SHA-256: {old_sha256}). "
                "Activa «Forzar diff (--force-diff)» si quieres ejecutar el análisis igualmente."
            ),
        )

    for engine in engines:
        if engine not in ENGINES:
            raise HTTPException(status_code=400, detail=f"Motor desconocido: {engine}")

    try:
        parsed_base_address = parse_base_address(base_address)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    effective_bsim_full = bool(bsim and bsim_full)

    project_name = project_name or f"{Path(old.filename or 'old').stem}_vs_{Path(new.filename or 'new').stem}"

    create_kwargs = {
        "old_bytes": old_bytes,
        "new_bytes": new_bytes,
        "new_filename": new.filename,
        "old_filename": old.filename,
        "project_name": project_name,
        "engines": engines,
        "provider": provider,
        "model": model,
        "max_iterations": max_iterations,
        "decompiler_timeout": decompiler_timeout,
        "bsim": bsim,
        "bsim_full": effective_bsim_full,
        "force_diff": force_diff,
        "min_func_len": min_func_len,
        "no_symbols": no_symbols,
        "context_threshold": context_threshold,
        "dynamic_analysis": dynamic_analysis,
    }
    if parsed_base_address is not None:
        create_kwargs["base_address"] = parsed_base_address

    if not _execution_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Ya hay un análisis o consulta del agente en curso.")
    try:
        record = analysis_model.create(**create_kwargs)
        background_tasks.add_task(run_analysis_pipeline, record["id"], True)
    except ValueError as exc:
        _execution_lock.release()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        _execution_lock.release()
        raise
    return record


def get_report_controller(project_name: str) -> dict:
    """Obtiene el informe y los diffs normalizados de un análisis (GET /api/analyses/{id}/report)."""
    record = analysis_model.get_project_metadata(project_name)
    if record is None:
        raise HTTPException(status_code=404, detail="Análisis no encontrado.")

    report_path = Path(record["paths"]["reportMd"])
    agent_path = Path(record["paths"]["agentJson"])
    normalized_json = Path(record["paths"]["normalizedJson"])

    metrics: list[dict] = []
    if agent_path.is_file():
        agent_run = json.loads(agent_path.read_text(encoding="utf-8"))
        content = analysis_model.extract_final_answer(agent_run["history"])
        metrics = agent_run.get("metrics", [])
    elif report_path.is_file():
        content = report_path.read_text(encoding="utf-8")
    else:
        content = ""

    changes_out: list[dict] = []
    dynamic_analysis: dict | None = None
    dynamic_runs: dict[str, dict] = {}

    if normalized_json.is_file():
        normalized = json.loads(normalized_json.read_text(encoding="utf-8"))
        analyses = normalized["analyses"]
        dynamic_analysis = analyses.get("dynamic_analysis")
        dynamic_runs = analyses.get("dynamic_runs") or {}
        for item in analyses["static_analysis"]["changes"]:
            old_fn = item["old_function"]
            new_fn = item["new_function"]
            fn_name = (old_fn or new_fn)["name"]
            changes_out.append(
                {
                    "id": item["change_id"],
                    "kind": item["type"],
                    "functionName": fn_name,
                    "before": old_fn["code"].splitlines() if old_fn else [],
                    "after": new_fn["code"].splitlines() if new_fn else [],
                }
            )

    return {
        "id": project_name,
        "stopReason": record["stopReason"],
        "content": content,
        "metrics": metrics,
        "changes": changes_out,
        "dynamicAnalysis": dynamic_analysis,
        "dynamicRuns": dynamic_runs,
    }


    

def get_traces_controller(project_name: str) -> dict:
    """Obtiene las trazas de ejecución y consultas del agente (GET /api/analyses/{id}/traces)."""
    record = analysis_model.get_project_metadata(project_name)
    
    if not record:
        raise HTTPException(status_code=404, detail=f"Análisis {project_name} no encontrado.")

    agent_path = Path(record["paths"]["agentJson"])

    tool_calls: list[dict] = []
    messages: list[dict] = []
    iterations = None

    if agent_path.is_file():
        agent_run = json.loads(agent_path.read_text(encoding="utf-8"))
        tool_calls = analysis_model.extract_tool_calls(agent_run["history"])
        messages = analysis_model.extract_messages(agent_run["history"])
        iterations = {
            "iterations": agent_run["iterations"]["iterations"],
            "maxIterations": agent_run["iterations"]["max_iterations"],
        }

    return {
        "stage": record["stage"],
        "status": record["status"],
        "iterations": iterations,
        "logs": record["logs"],
        "toolCalls": tool_calls,
        "messages": messages,
    }



def send_chat_message_controller(project_name: str, body: ChatRequest, ignoreMissingHistory: bool = False) -> dict:
    """Ejecuta un turno de conversación con el agente sobre el proyecto Ghidra (POST /api/analyses/{id}/chat)."""
    record = analysis_model.get_project_metadata(project_name)
    if not record:
        raise HTTPException(status_code=404, detail=f"Análisis {project_name} no encontrado.")

    ghidra_project_file = Path(record["paths"]["ghidraGpr"])
    agent_history = Path(record["paths"]["agentJson"])
    old = Path(record["paths"]["old"])
    new = Path(record["paths"]["new"])

    if not ghidra_project_file.is_file() or not old.is_file() or not new.is_file():
        raise HTTPException(status_code=404, detail=f"Archivos de análisis no encontrados para {project_name}.")

    if not agent_history.is_file() and not ignoreMissingHistory:
        raise HTTPException(status_code=404, detail=f"Historial de agente no encontrado para {project_name}.")

    if not _execution_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Ya hay un análisis o consulta del agente en curso.")

    adapter = None
    try:
        adapter = create_adapter(body.provider, body.model)
        agent_data = json.loads(agent_history.read_text(encoding="utf-8")) if agent_history.is_file() else None
        chat_instructions = (agent_data or {}).get("instructions") or INSTRUCTIONS
        existing_metrics = (agent_data or {}).get("metrics", [])

        programs = [f"/{path.name}-{sha1_file(path.resolve())[:6]}" for path in (old, new)]
        normalized_json = Path(record["paths"]["normalizedJson"])
        normalized = json.loads(normalized_json.read_text(encoding="utf-8")) if normalized_json.is_file() else None
        extra_tools, tool_handlers = create_dynamic_runner(old, new, project_name, record["config"].get("dynamicAnalysis"))
        if normalized is not None:
            aux_tools.load_report(normalized)
        session.open(ghidra_project_file, *programs)
        result = adapter.agent_loop(
            prompt=body.text,
            instructions=chat_instructions,
            tools=[*tools_schemas, *extra_tools],
            max_iterations=record["config"]["maxIterations"],
            initial_history=agent_data["history"] if agent_data else None,
            on_progress=lambda _stage, text: analysis_model.append_log(project_name, text),
            tool_handlers=tool_handlers,
        )
        updated_metrics = aux_tools.get_assessment_metrics()
        dynamic_runs = aux_tools.get_dynamic_runs()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al ejecutar el agente: {str(e)}")
    finally:
        aux_tools.clear_report()
        session.close()
        if adapter is not None:
            adapter.client.close()
        _execution_lock.release()

    if normalized is not None and dynamic_runs:
        normalized["analyses"]["dynamic_runs"] = dynamic_runs
        normalized_json.write_text(json.dumps(normalized, separators=(',', ':'), ensure_ascii=False), encoding="utf-8")

    result["instructions"] = chat_instructions
    result["metrics"] = updated_metrics or existing_metrics
    agent_history.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    analysis_model.update(project_name, messages=analysis_model.extract_messages(result["history"]))

    return {
        "stopReason": result["stop_reason"],
        "messages": analysis_model.extract_messages(result["new_items"], skip_initial_prompt=False),
    }


def _project_dir(project_name: str) -> Path:
    record = analysis_model.get_project_metadata(project_name)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Análisis {project_name} no encontrado.")
    return Path(record["paths"]["dir"]).resolve()


def list_json_files_controller(project_name: str) -> list[dict]:
    """Lista los `.json` generados en el análisis (GET /api/analyses/{id}/json-files)."""
    project_dir = _project_dir(project_name)
    files = [
        {"path": p.relative_to(project_dir).as_posix(), "name": p.name, "size": p.stat().st_size}
        for p in project_dir.rglob("*.json")
        if p.relative_to(project_dir).parts[:1] != ("ghidra",)
    ]
    return sorted(files, key=lambda f: (f["path"] != "json/patchlens/normalized.json", f["path"]))


def get_json_file_controller(project_name: str, file_path: str) -> Response:
    """Devuelve un `.json` del análisis (GET /api/analyses/{id}/json-files/content)."""
    project_dir = _project_dir(project_name)
    target = (project_dir / file_path).resolve()
    if not target.is_relative_to(project_dir) or target.suffix != ".json" or not target.is_file():
        raise HTTPException(status_code=404, detail=f"Archivo JSON no encontrado: {file_path}")
    return Response(content=target.read_bytes(), media_type="application/json")


def delete_analysis_controller(project_name: str) -> dict:
    """Elimina la carpeta de un análisis guardado (POST /api/analyses/{id}/delete)."""
    record = analysis_model.get_project_metadata(project_name)
    if record and record.get("status") == "running" and _execution_lock.locked():
        raise HTTPException(status_code=409, detail="No se puede eliminar un análisis en ejecución.")
    if not analysis_model.delete(project_name):
        raise HTTPException(status_code=404, detail=f"Análisis {project_name} no encontrado.")
    return {"deleted": True, "id": project_name}