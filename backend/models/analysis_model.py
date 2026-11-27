"""Modelo de persistencia de cada proyecto de análisis en `proyectos/<project_name>/`."""

"""
Estructura de cada proyecto:
proyectos/<project_name>/
├── meta.json                        (metadatos web: status, stage, logs, config)
├── binaries/                        (binarios subidos desde la web)
│   ├── old/<nombre_original>
│   └── new/<nombre_original>
├── logs/                            (logs de cada motor de Ghidriff)
│   └── <Engine>.log
├── json/
│   ├── ghidriff/                    (JSON crudos de cada motor)
│   │   └── <Engine>.ghidriff.json
│   └── patchlens/                   (JSON normalizado multimotor esquema 3.0)
│       └── normalized.json
├── dynamic/                         (salidas de la VM: old/ y new/)
├── agent/
│   ├── report.md                    (informe final del agente)
│   └── history/                     (historial del agente y futuras compactaciones)
│       └── agent_run.json
└── ghidra/                          (único proyecto de Ghidra compartido)
    ├── ghidra.gpr
    ├── ghidra.rep/
    ├── symbols/
    └── gzfs/
"""

import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

MAX_META_LOGS = 1000


class AnalysisModel:
    """Gestiona los metadatos y resultados de cada análisis en `proyectos/<project_name>/`."""

    def __init__(self, root_dir: str | Path = "proyectos") -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    @staticmethod
    def _validate_name(name: str | None, label: str) -> str:
        if not name or name in {".", ".."} or Path(name).name != name or "/" in name or "\\" in name:
            raise ValueError(f"{label} no válido: {name!r}")
        return name

    def _meta_path(self, project_name: str) -> Path:
        return self.root / project_name / "meta.json"

    def _save(self, project_name: str, data: dict[str, Any]) -> None:
        target = self._meta_path(project_name)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)

    def create(
        self,
        *,
        old_filename: str,
        old_bytes: bytes,
        new_filename: str,
        new_bytes: bytes,
        project_name: str,
        engines: list[str],
        provider: str,
        model: str | None,
        max_iterations: int,
        decompiler_timeout: int = 60,
        bsim: bool = True,
        bsim_full: bool = True,
        force_diff: bool = False,
        min_func_len: int = 10,
        base_address: int | None = None,
        no_symbols: bool = False,
        context_threshold: int = 180000,
        dynamic_analysis: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Crea `proyectos/<project_name>/`, guarda los 2 binarios y escribe `meta.json`."""
        project_name = self._validate_name(project_name, "Nombre de proyecto")
        old_filename = self._validate_name(old_filename, "Nombre de archivo")
        new_filename = self._validate_name(new_filename, "Nombre de archivo")
        project_dir = (self.root / project_name).resolve()
        if project_dir.parent != self.root:
            raise ValueError("Ruta de proyecto fuera del directorio raíz.")

        stored_old_name = f"old_{old_filename}" if old_filename == new_filename else old_filename
        stored_new_name = f"new_{new_filename}" if old_filename == new_filename else new_filename
        old_path = project_dir / "binaries" / "old" / stored_old_name
        new_path = project_dir / "binaries" / "new" / stored_new_name
        old_path.parent.mkdir(parents=True, exist_ok=True)
        new_path.parent.mkdir(parents=True, exist_ok=True)
        old_path.write_bytes(old_bytes)
        new_path.write_bytes(new_bytes)

        now_ms = int(time.time() * 1000)
        record: dict[str, Any] = {
            "id": project_name,
            "name": project_name,
            "status": "running",
            "stage": 0,
            "stopReason": None,
            "createdAt": now_ms,
            "startedAt": now_ms,
            "endedAt": None,
            "paths": {
                "dir": str(project_dir),
                "old": str(old_path),
                "new": str(new_path),
                "ghidraGpr": str(project_dir / "ghidra" / "ghidra.gpr"),
                "normalizedJson": str(project_dir / "json" / "patchlens" / "normalized.json"),
                "reportMd": str(project_dir / "agent" / "report.md"),
                "agentJson": str(project_dir / "agent" / "history" / "agent_run.json"),
            },
            "config": {
                "projectName": project_name,
                "oldFile": {"name": old_filename, "size": len(old_bytes)},
                "newFile": {"name": new_filename, "size": len(new_bytes)},
                "engines": engines,
                "provider": provider,
                "model": model,
                "maxIterations": max_iterations,
                "decompilerTimeout": decompiler_timeout,
                "bsim": bsim,
                "bsimFull": bool(bsim and bsim_full),
                "forceDiff": force_diff,
                "minFuncLen": min_func_len,
                **({"baseAddress": base_address} if base_address is not None else {}),
                "noSymbols": no_symbols,
                "contextThreshold": context_threshold,
                "dynamicAnalysis": dynamic_analysis,
            },
            "summary": None,
            "logs": [{"at": now_ms, "text": "Preparación del contexto de análisis."}],
            "messages": [],
        }

        self._save(project_name, record)
        return record

    def _read_meta(self, project_name: str) -> dict[str, Any] | None:
        if not project_name or Path(project_name).name != project_name:
            return None
        path = self._meta_path(project_name)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _with_agent_messages(self, record: dict[str, Any]) -> dict[str, Any]:
        if not record.get("messages"):
            agent_path = Path(record["paths"]["agentJson"])
            if agent_path.is_file():
                agent_run = json.loads(agent_path.read_text(encoding="utf-8"))
                record["messages"] = self.extract_messages(agent_run["history"])
        return record

    def get_project_metadata(self, project_name: str) -> dict[str, Any] | None:
        """Devuelve el diccionario de `meta.json` o `None` si no existe."""
        record = self._read_meta(project_name)
        return self._with_agent_messages(record) if record is not None else None

    def list_all(self) -> list[dict[str, Any]]:
        """Lista todos los análisis guardados en `proyectos/*/meta.json` (más recientes primero)."""
        items = [
            self._with_agent_messages(json.loads(meta_file.read_text(encoding="utf-8")))
            for meta_file in self.root.glob("*/meta.json")
        ]
        items.sort(key=lambda item: item["createdAt"], reverse=True)
        return items

    def update(self, project_name: str, **fields: Any) -> dict[str, Any] | None:
        """Actualiza campos en `meta.json`."""
        with self._lock:
            record = self._read_meta(project_name)
            if record is None:
                return None
            record.update(fields)
            self._save(project_name, record)
            return record

    def append_log(self, project_name: str, text: str, stage: int | None = None) -> None:
        """Añade una línea a `logs` y opcionalmente actualiza `stage`."""
        with self._lock:
            record = self._read_meta(project_name)
            if record is None:
                return
            if stage is not None:
                record["stage"] = stage
            record["logs"].append({"at": int(time.time() * 1000), "text": text})
            if len(record["logs"]) > MAX_META_LOGS:
                record["logs"] = record["logs"][-MAX_META_LOGS:]
            self._save(project_name, record)

    def delete(self, project_name: str) -> bool:
        """Elimina la subcarpeta del análisis en `proyectos/<project_name>/`."""
        if not project_name or Path(project_name).name != project_name:
            return False
        project_dir = (self.root / project_name).resolve()
        if project_dir.parent != self.root or not project_dir.is_dir():
            return False
        shutil.rmtree(project_dir)
        return True


    @staticmethod
    def extract_tool_calls(history: list[dict]) -> list[dict]:
        """Convierte los pares `function_call` + `function_call_output` del agente en `ToolCall`."""
        outputs_by_id = {
            entry["call_id"]: json.loads(entry["output"])
            for entry in history
            if entry.get("type") == "function_call_output"
        }

        tool_calls: list[dict] = []
        for entry in history:
            if entry.get("type") != "function_call":
                continue
            call_id = entry["call_id"]
            args = json.loads(entry["arguments"])
            result = outputs_by_id.get(call_id)
            is_error = isinstance(result, dict) and result.get("call_result") == "error"
            target_parts = [
                str(args[k])
                for k in ("function_name", "name", "address", "query", "version")
                if k in args
            ]

            tool_calls.append({
                "id": call_id,
                "name": entry["name"],
                "target": " · ".join(target_parts) if target_parts else None,
                "status": "error" if is_error else ("ok" if call_id in outputs_by_id else "running"),
                "args": args,
                "result": result,
            })
        return tool_calls

    @staticmethod
    def extract_messages(history: list[dict], skip_initial_prompt: bool = True) -> list[dict]:
        """Convierte el historial del agente (`history`) en elementos `ChatMessage`."""
        tools_by_id = {
            tool["id"]: tool
            for tool in AnalysisModel.extract_tool_calls(history)
        }
        messages: list[dict] = []
        for index, item in enumerate(history):
            if item.get("role") == "user":
                if skip_initial_prompt and index == 0:
                    continue
                messages.append({
                    "id": f"user_{index}",
                    "role": "user",
                    "kind": "text",
                    "text": item["content"],
                })
            elif item.get("type") == "function_call":
                call_id = item["call_id"]
                messages.append({
                    "id": call_id,
                    "role": "agent",
                    "kind": "tool",
                    "tool": tools_by_id[call_id],
                })
            elif item.get("type") == "message":
                text = "".join(
                    part["text"]
                    for part in item.get("content", [])
                    if part.get("type") == "output_text"
                )
                messages.append({
                    "id": item["id"],
                    "role": "agent",
                    "kind": "text",
                    "phase": item.get("phase"),
                    "text": text,
                })
        return messages

    @staticmethod
    def extract_final_answer(history: list[dict]) -> str:
        """Extrae el texto del `final_answer` inicial (o el último mensaje sin `phase` en proveedores compatibles)."""
        fallback = ""
        for index, item in enumerate(history):
            if index > 0 and item.get("role") == "user":
                break
            if item.get("type") == "message":
                text = "".join(
                    part["text"]
                    for part in item.get("content", [])
                    if part.get("type") == "output_text"
                )
                if item.get("phase") == "final_answer":
                    return text
                if item.get("phase") is None and text:
                    fallback = text
        return fallback


analysis_model = AnalysisModel()
