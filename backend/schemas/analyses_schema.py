"""Esquemas de validación y respuesta para /api/analyses/* (OpenAPI 3.1)."""

from typing import Any, Literal
from pydantic import BaseModel, Field

EngineId = Literal["VersionTrackingDiff", "SimpleDiff", "StructualGraphDiff"]
ProviderName = Literal["chatgpt", "api-key"]
AnalysisStatus = Literal["running", "complete", "stopped", "error"]
StopReason = Literal[
    "completed",
    "max_iterations_reached",
    "api_error",
    "incomplete_response",
    "model_error",
    "refused",
    "unexpected_output",
]


class BinaryMeta(BaseModel):
    name: str
    size: int
    sha256: str | None = None


class AnalysisConfig(BaseModel):
    projectName: str | None = None
    oldFile: BinaryMeta
    newFile: BinaryMeta
    engines: list[str]
    provider: ProviderName = "api-key"
    model: str | None = None
    maxIterations: int = 6
    timeout: int = 1800


class AnalysisCounts(BaseModel):
    changes: int = 0
    matches: int = 0
    conflicts: int = 0


class ToolCall(BaseModel):
    id: str
    name: str
    target: str | None = None
    status: Literal["ok", "running", "error"] = "ok"
    args: dict[str, Any] = Field(default_factory=dict)
    result: Any = None


class LogEntry(BaseModel):
    at: int
    text: str


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "agent"]
    kind: Literal["text", "tool"]
    phase: Literal["commentary", "final_answer"] | None = None
    text: str | None = None
    tool: ToolCall | None = None


class AnalysisSummary(BaseModel):
    id: str
    name: str
    status: AnalysisStatus
    stage: int = 0
    stopReason: StopReason | None = None
    createdAt: int
    startedAt: int
    endedAt: int | None = None
    config: AnalysisConfig
    summary: AnalysisCounts | None = None
    logs: list[LogEntry] = Field(default_factory=list)
    messages: list[ChatMessage] = Field(default_factory=list)


class FunctionChangeItem(BaseModel):
    id: str
    kind: Literal["added", "deleted", "modified"]
    functionName: str
    before: list[str] = Field(default_factory=list)
    after: list[str] = Field(default_factory=list)


class AnalysisReport(BaseModel):
    id: str
    stopReason: StopReason | None = None
    content: str
    changes: list[FunctionChangeItem] = Field(default_factory=list)


class IterationCount(BaseModel):
    iterations: int = 0
    maxIterations: int = 0


class AnalysisTraces(BaseModel):
    stage: int = 0
    status: AnalysisStatus = "running"
    iterations: IterationCount | None = None
    logs: list[LogEntry] = Field(default_factory=list)
    toolCalls: list[ToolCall] = Field(default_factory=list)
    messages: list[ChatMessage] = Field(default_factory=list)


class ChatRequest(BaseModel):
    text: str = Field(min_length=1)
    provider: ProviderName 
    model: str 


class ChatResponse(BaseModel):
    stopReason: StopReason | None = None
    messages: list[ChatMessage]


class DeleteAnalysisResponse(BaseModel):
    deleted: bool
    id: str
