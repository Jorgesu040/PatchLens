"""Controlador de análisis (/api/analyses/*)"""

import json
from pathlib import Path
import time

from fastapi import BackgroundTasks, HTTPException, UploadFile
from backend.models.analysis_model import analysis_model
from backend.schemas.analyses_schema import ChatRequest
from ghidriff.utils import sha1_file

from AI import INSTRUCTIONS
from AIAdapters import create_adapter
from GhidriffParser import ENGINES
from model_tools.ghidra_session import session
from model_tools.schema_tools import tools_schemas
from Main import run_pipeline


def run_analysis_pipeline(project_name: str) -> None:
    """Tarea que corre en segundo plano (BackgroundTasks) al crear un análisis."""
    record = analysis_model.get_project_metadata(project_name)
    config = record["config"]

    try:
        result = run_pipeline(
            engines=config["engines"],
            old=Path(record["paths"]["old"]),
            new=Path(record["paths"]["new"]),
            project_name=project_name,
            timeout=config["timeout"],
            model=config["model"],
            provider=config["provider"],
            max_iterations=config["maxIterations"],
            on_progress=lambda stage, text: analysis_model.append_log(
                project_name, text, stage=stage
            ),
        )

        agent_path = Path(record["paths"]["agentJson"])
        if agent_path.is_file():
            agent_data = json.loads(agent_path.read_text(encoding="utf-8"))
            stop_reason = agent_data["stop_reason"]
            messages = analysis_model.extract_messages(agent_data["history"])
        else:
            stop_reason = "completed"
            messages = []

        analysis_model.update(
            project_name,
            status="complete",
            stage=4,
            stopReason=stop_reason,
            endedAt=int(time.time() * 1000),
            summary={
                "changes": len(result["changes"]),
                "matches": len(result["matches"]),
                "conflicts": len(result["conflicts"]),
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
    timeout: int,
) -> dict:
    """Crea un nuevo análisis y lanza `run_analysis_pipeline` en segundo plano (POST /api/analyses)."""
    old_bytes = await old.read()
    new_bytes = await new.read()

    if not old_bytes or not new_bytes:
        raise HTTPException(status_code=400, detail="Archivos binarios vacíos.")

    for engine in engines:
        if engine not in ENGINES:
            raise HTTPException(status_code=400, detail=f"Motor desconocido: {engine}")

    project_name = project_name or f"{Path(old.filename or 'old').stem}_vs_{Path(new.filename or 'new').stem}"

    record = analysis_model.create(
        old_bytes=old_bytes,
        new_bytes=new_bytes,
        new_filename=new.filename,
        old_filename=old.filename,
        project_name=project_name,
        engines=engines,
        provider=provider,
        model=model,
        max_iterations=max_iterations,
        timeout=timeout,
    )

    background_tasks.add_task(run_analysis_pipeline, record["id"])
    return record


def get_report_controller(project_name: str) -> dict:
    """Obtiene el informe y los diffs normalizados de un análisis (GET /api/analyses/{id}/report)."""
    record = analysis_model.get_project_metadata(project_name)
    if record is None:
        raise HTTPException(status_code=404, detail="Análisis no encontrado.")

    report_path = Path(record["paths"]["reportMd"])
    agent_path = Path(record["paths"]["agentJson"])
    normalized_json = Path(record["paths"]["normalizedJson"])

    if agent_path.is_file():
        agent_run = json.loads(agent_path.read_text(encoding="utf-8"))
        content = analysis_model.extract_final_answer(agent_run["history"])
    elif report_path.is_file():
        content = report_path.read_text(encoding="utf-8")
    else:
        content = ""

    changes_out: list[dict] = []

    if normalized_json.is_file():
        normalized = json.loads(normalized_json.read_text(encoding="utf-8"))
        for item in normalized["changes"]:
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
        "changes": changes_out,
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

    adapter = create_adapter(body.provider, body.model)
    agent_data = json.loads(agent_history.read_text(encoding="utf-8")) if agent_history.is_file() else None

    programs = [f"/{path.name}-{sha1_file(path.resolve())[:6]}" for path in (old, new)]
    try:
        session.open(ghidra_project_file, *programs)
        result = adapter.agent_loop(
            prompt=body.text,
            instructions=INSTRUCTIONS,
            tools=tools_schemas,
            max_iterations=record["config"]["maxIterations"],
            initial_history=agent_data["history"] if agent_data else None,
            on_progress=lambda _stage, text: analysis_model.append_log(project_name, text),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al ejecutar el agente: {str(e)}")
    finally:
        session.close()
        adapter.client.close()

    agent_history.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    analysis_model.update(project_name, messages=analysis_model.extract_messages(result["history"]))

    return {
        "stopReason": result["stop_reason"],
        "messages": analysis_model.extract_messages(result["new_items"], skip_initial_prompt=False),
    }


def delete_analysis_controller(project_name: str) -> dict:
    """Elimina la carpeta de un análisis guardado (POST /api/analyses/{id}/delete)."""
    if not analysis_model.delete(project_name):
        raise HTTPException(status_code=404, detail=f"Análisis {project_name} no encontrado.")
    return {"deleted": True, "id": project_name}