"""Rutas de /api/analyses/*."""

import json
from typing import Literal
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, Response, UploadFile
from backend.controllers.analyses_controller import (
    create_analysis_controller,
    delete_analysis_controller,
    get_json_file_controller,
    get_report_controller,
    get_traces_controller,
    list_analyses_controller,
    list_json_files_controller,
    send_chat_message_controller,
)
from backend.schemas.analyses_schema import (
    AnalysisJsonFile,
    AnalysisReport,
    AnalysisSummary,
    AnalysisTraces,
    ChatRequest,
    ChatResponse,
    DeleteAnalysisResponse,
)

router = APIRouter(tags=["analyses"])


@router.get("", response_model=list[AnalysisSummary])
def list_analyses() -> list[dict]:
    return list_analyses_controller()


@router.post("", response_model=AnalysisSummary, status_code=201)
async def create_analysis(
    background_tasks: BackgroundTasks,
    old: UploadFile = File(..., description="Binario versión anterior (01 / ANTES)"),
    new: UploadFile = File(..., description="Binario versión nueva (02 / DESPUÉS)"),
    project_name: str | None = Form(default=None),
    engines: list[str] = Form(...),
    provider: Literal["chatgpt", "api-key"] = Form(default="api-key"),
    model: str | None = Form(default=None),
    max_iterations: int = Form(default=6, ge=1),
    decompiler_timeout: int = Form(default=60, ge=1),
    bsim: bool = Form(default=True),
    bsim_full: bool = Form(default=True),
    force_diff: bool = Form(default=False),
    min_func_len: int = Form(default=10, ge=1),
    base_address: str | None = Form(default=None),
    no_symbols: bool = Form(default=False),
    context_threshold: int = Form(default=180000, ge=1),
    dynamic_analysis: str | None = Form(default=None),
) -> dict:
    parsed_dynamic = None
    if dynamic_analysis:
        try:
            parsed_dynamic = json.loads(dynamic_analysis)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"JSON inválido en dynamic_analysis: {exc}") from exc
        if not isinstance(parsed_dynamic, dict):
            raise HTTPException(status_code=400, detail="dynamic_analysis debe ser un objeto JSON.")

    controller_kwargs = {
        "background_tasks": background_tasks,
        "old": old,
        "new": new,
        "project_name": project_name,
        "engines": engines,
        "provider": provider,
        "model": model,
        "max_iterations": max_iterations,
        "decompiler_timeout": decompiler_timeout,
        "bsim": bsim,
        "bsim_full": bsim_full,
        "force_diff": force_diff,
        "min_func_len": min_func_len,
        "no_symbols": no_symbols,
        "context_threshold": context_threshold,
        "dynamic_analysis": parsed_dynamic,
    }
    if base_address is not None:
        controller_kwargs["base_address"] = base_address

    return await create_analysis_controller(**controller_kwargs)


@router.get("/{id}/report", response_model=AnalysisReport)
def get_report(id: str) -> dict:
    return get_report_controller(id)


@router.get("/{id}/traces", response_model=AnalysisTraces)
def get_traces(id: str) -> dict:
    return get_traces_controller(id)


@router.get("/{id}/json-files", response_model=list[AnalysisJsonFile])
def list_json_files(id: str) -> list[dict]:
    return list_json_files_controller(id)


@router.get("/{id}/json-files/content")
def get_json_file_content(id: str, path: str = Query(..., min_length=1)) -> Response:
    return get_json_file_controller(id, path)


@router.post("/{id}/chat", response_model=ChatResponse)
def send_message(id: str, body: ChatRequest) -> dict:
    return send_chat_message_controller(id, body)


@router.post("/{id}/delete", response_model=DeleteAnalysisResponse)
def delete_analysis(id: str) -> dict:
    return delete_analysis_controller(id)
