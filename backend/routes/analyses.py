"""Rutas de /api/analyses/*."""

from typing import Literal
from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile
from backend.controllers.analyses_controller import (
    create_analysis_controller,
    delete_analysis_controller,
    get_report_controller,
    get_traces_controller,
    list_analyses_controller,
    send_chat_message_controller,
)
from backend.schemas.analyses_schema import (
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
    timeout: int = Form(default=1800, ge=1),
) -> dict:
    return await create_analysis_controller(
        background_tasks=background_tasks,
        old=old,
        new=new,
        project_name=project_name,
        engines=engines,
        provider=provider,
        model=model,
        max_iterations=max_iterations,
        timeout=timeout,
    )


@router.get("/{id}/report", response_model=AnalysisReport)
def get_report(id: str) -> dict:
    return get_report_controller(id)


@router.get("/{id}/traces", response_model=AnalysisTraces)
def get_traces(id: str) -> dict:
    return get_traces_controller(id)


@router.post("/{id}/chat", response_model=ChatResponse)
def send_message(id: str, body: ChatRequest) -> dict:
    return send_chat_message_controller(id, body)


@router.post("/{id}/delete", response_model=DeleteAnalysisResponse)
def delete_analysis(id: str) -> dict:
    return delete_analysis_controller(id)
