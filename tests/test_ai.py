import json
import os
import stat
import tempfile
import time
from types import SimpleNamespace as Event
import unittest
from unittest.mock import MagicMock, patch

from openai import APIError
from openai.types.responses import (
    Response,
    ResponseCompactionItem,
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
    ResponseUsage,
)
from openai.types.responses.response_usage import InputTokensDetails, OutputTokensDetails

from AI import analyze_report, final_report, BUDGET_NOTE, INSTRUCTIONS, REDUCED_MODE_NOTE
from AIAdapters import APIKeyAdapter, ChatGPTAdapter, ResponsesAdapter, create_adapter
from ChatGPTAuth import ChatGPTSession, REQUIRED_SCOPES
from backend.models.analysis_model import AnalysisModel
from model_tools import aux_tools


class AdapterTests(unittest.TestCase):
    def stream(self, adapter, events):
        client = MagicMock()
        client.responses.create.return_value.__enter__.return_value = iter(events)
        adapter.client = client
        result = adapter.generate(
            history=[{"role": "user", "content": "evidence"}],
            tools=[], instructions="instructions")
        return result, client.responses.create.call_args

    def test_both_adapters_share_request_but_use_separate_credentials(self):
        session = MagicMock()
        session.access_token.return_value = "oauth-test"
        with patch.dict(os.environ, {"OPENAI_API_KEY": "api-test"}), patch("AIAdapters.OpenAI"):
            for adapter, key in ((APIKeyAdapter("test-model"), "api-test"),
                                 (ChatGPTAdapter("test-model", session), "oauth-test")):
                response = Event(status="completed", error=None, output=[], output_text="report")
                result, request = self.stream(adapter, [
                    Event(type="response.output_text.delta", delta="report"),
                    Event(type="response.completed", response=response)])
                self.assertIs(result, response)
                self.assertEqual(adapter.credential(), key)
                self.assertEqual(request.kwargs["input"], [{"role": "user", "content": "evidence"}])
                self.assertFalse(request.kwargs["store"])
                self.assertTrue(request.kwargs["stream"])

    def test_stream_without_terminal_or_with_error_is_rejected(self):
        for terminal in (None, "error"):
            events = [Event(type="response.output_text.delta", delta="partial")]
            if terminal:
                events.append(Event(type=terminal))
            with self.subTest(terminal=terminal), patch("AIAdapters.OpenAI"), self.assertRaises(RuntimeError):
                self.stream(ChatGPTAdapter("test", MagicMock()), events)

    def test_missing_api_key_does_not_use_chatgpt(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            APIKeyAdapter("test").credential()
        with self.assertRaises(ValueError):
            create_adapter("unknown", "test")

    def test_report_is_passed_as_untrusted_evidence(self):
        adapter = MagicMock()
        run = {"history": [], "stop_reason": "completed", "iterations": {}}
        adapter.agent_loop.return_value = run
        report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [{"change_id": "change_0000"}],
                    "matches": [],
                    "conflicts": [],
                },
            },
        }
        self.assertEqual(analyze_report(report, adapter), run)
        adapter.generate.assert_not_called()
        request = adapter.agent_loop.call_args.kwargs
        self.assertEqual(json.loads(request["prompt"]), report)
        self.assertEqual(request["tools"], [])
        self.assertEqual(request["instructions"], INSTRUCTIONS + BUDGET_NOTE.format(max_iterations=6))
        self.assertIn("máximo de 6 iteraciones", request["instructions"])

    def test_reduced_mode_strips_code_keeps_original_and_loads_report(self):
        adapter = MagicMock()
        report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [
                        {
                            "change_id": "change_0039",
                            "type": "modified",
                            "old_function": {"name": "fn", "address": "0010", "code": "old_body"},
                            "new_function": {"name": "fn", "address": "0020", "code": "new_body"},
                        },
                    ],
                    "matches": [],
                    "conflicts": [],
                },
            },
        }

        def fake_loop(**kwargs):
            code = aux_tools.get_change_code("change_0039")
            self.assertEqual(code["old_code"], "old_body")
            self.assertEqual(code["new_code"], "new_body")
            return {"history": [], "stop_reason": "completed", "iterations": {}}

        adapter.agent_loop.side_effect = fake_loop
        analyze_report(report, adapter, initial_token_threshold=10)

        original_change = report["analyses"]["static_analysis"]["changes"][0]
        self.assertEqual(original_change["old_function"]["code"], "old_body")
        self.assertEqual(original_change["new_function"]["code"], "new_body")

        request = adapter.agent_loop.call_args.kwargs
        sent_change = json.loads(request["prompt"])["analyses"]["static_analysis"]["changes"][0]
        self.assertNotIn("code", sent_change["old_function"])
        self.assertNotIn("code", sent_change["new_function"])
        self.assertEqual(sent_change["change_id"], "change_0039")
        self.assertIn(REDUCED_MODE_NOTE.strip(), request["instructions"])
        with self.assertRaises(RuntimeError):
            aux_tools.get_change_code("change_0039")

    def test_compaction_keeps_full_history_and_slices_next_request_context(self):
        with patch("AIAdapters.OpenAI"):
            adapter = ResponsesAdapter("gpt-6.1-sol", lambda: "key")

        compaction_item = ResponseCompactionItem(
            id="cmp_1",
            type="compaction",
            encrypted_content="enc_blob_secret",
            created_by="server",
        )
        call_item = ResponseFunctionToolCall(
            type="function_call",
            name="evaluate_expression",
            arguments='{"expression": "2 + 2"}',
            call_id="call_after_cmp",
        )
        final_msg = ResponseOutputMessage(
            id="msg_final",
            type="message",
            role="assistant",
            status="completed",
            phase="final_answer",
            content=[ResponseOutputText(type="output_text", text="Listo", annotations=[])],
        )
        usage1 = ResponseUsage(
            input_tokens=150_000,
            input_tokens_details=InputTokensDetails(cache_write_tokens=0, cached_tokens=4000),
            output_tokens=120,
            output_tokens_details=OutputTokensDetails(reasoning_tokens=20),
            total_tokens=150_120,
        )
        usage2 = ResponseUsage(
            input_tokens=25_000,
            input_tokens_details=InputTokensDetails(cache_write_tokens=0, cached_tokens=1000),
            output_tokens=80,
            output_tokens_details=OutputTokensDetails(reasoning_tokens=10),
            total_tokens=25_080,
        )

        resp1 = Response.model_construct(output=[], error=None, status="completed", usage=usage1)
        resp2 = Response.model_construct(output=[final_msg], error=None, status="completed", usage=usage2)

        stream1 = [
            Event(type="response.compaction.compacting", item_id="cmp_1", output_index=0, sequence_number=1),
            Event(type="response.output_item.done", output_index=0, item=compaction_item),
            Event(type="response.output_item.done", output_index=1, item=call_item),
            Event(type="response.completed", response=resp1),
        ]
        stream2 = [
            Event(type="response.completed", response=resp2),
        ]
        adapter.client.responses.create.side_effect = [
            MagicMock(__enter__=MagicMock(return_value=iter(stream1))),
            MagicMock(__enter__=MagicMock(return_value=iter(stream2))),
        ]

        progress_messages = []
        result = adapter.agent_loop(
            prompt="entrada inicial larga",
            instructions="inst",
            tools=[],
            max_iterations=3,
            on_progress=lambda _stage, msg: progress_messages.append(msg),
        )

        self.assertEqual(result["stop_reason"], "completed")
        self.assertTrue(any("Compactando contexto" in msg for msg in progress_messages))

        # La traza completa conserva el prompt inicial, la compactación, la llamada, su salida y el mensaje final.
        types_in_full = [item.get("type", item.get("role")) for item in result["history"]]
        self.assertEqual(types_in_full, ["user", "compaction", "function_call", "function_call_output", "message"])

        # La segunda petición empieza en el item de compactación e incluye el par call + output (sin el prompt previo).
        second_input = adapter.client.responses.create.call_args_list[1].kwargs["input"]
        second_types = [
            item.get("type", item.get("role")) if isinstance(item, dict) else getattr(item, "type", None)
            for item in second_input
        ]
        self.assertEqual(second_types, ["compaction", "function_call", "function_call_output"])

        # Se registra el consumo final.
        self.assertEqual(result["usage"]["input_tokens"], 25_000)
        self.assertEqual(result["usage"]["total_tokens"], 25_080)

        # AnalysisModel tolera el item compaction en history.
        self.assertEqual(AnalysisModel.extract_final_answer(result["history"]), "Listo")
        self.assertEqual(len(AnalysisModel.extract_tool_calls(result["history"])), 1)
        self.assertEqual(len(AnalysisModel.extract_messages(result["history"])), 2)

    def test_context_length_exceeded_is_logged(self):
        with patch("AIAdapters.OpenAI"):
            adapter = ResponsesAdapter("gpt-6.1-sol", lambda: "key")
        adapter.client.responses.create.return_value.__enter__.return_value = iter([
            Event(type="error", code="context_length_exceeded"),
        ])
        result = adapter.agent_loop("prompt", "inst", [], 2)
        self.assertEqual(result["stop_reason"], "api_error")
        self.assertEqual(result["error"]["reason"], "context_length_exceeded")
        self.assertEqual(adapter.logs[-1]["error"]["reason"], "context_length_exceeded")

        api_error = APIError("context exceeded", request=MagicMock(), body={"code": "context_length_exceeded"})
        adapter.client.responses.create.side_effect = api_error
        result_api = adapter.agent_loop("prompt", "inst", [], 2)
        self.assertEqual(result_api["stop_reason"], "api_error")
        self.assertEqual(result_api["error"]["reason"], "context_length_exceeded")
        self.assertEqual(adapter.logs[-1]["error"]["reason"], "context_length_exceeded")

    def test_credential_refresh_pipeline_error_status_and_execution_lock(self):
        from pathlib import Path
        from fastapi import HTTPException
        from backend.controllers import analyses_controller
        from backend.schemas.analyses_schema import ChatRequest

        tokens = iter(["tok-init", "tok-1", "tok-2"])
        with patch("AIAdapters.OpenAI"):
            adapter = ResponsesAdapter("gpt-5", lambda: next(tokens))
        resp = Event(status="completed", error=None, output=[], output_text="ok")
        self.stream(adapter, [Event(type="response.completed", response=resp)])
        self.assertEqual(adapter.client.api_key, "tok-1")
        self.stream(adapter, [Event(type="response.completed", response=resp)])
        self.assertEqual(adapter.client.api_key, "tok-2")

        with tempfile.TemporaryDirectory() as tmpdir:
            model = AnalysisModel(tmpdir)
            record = model.create(
                old_filename="old.bin", old_bytes=b"O", new_filename="new.bin", new_bytes=b"N",
                project_name="err-status", engines=["SimpleDiff"], provider="api-key", model="gpt-5", max_iterations=2,
            )
            agent_json = Path(record["paths"]["agentJson"])
            agent_json.parent.mkdir(parents=True, exist_ok=True)
            agent_json.write_text(json.dumps({"stop_reason": "api_error", "history": []}), encoding="utf-8")
            fake_pipeline = {"analyses": {"static_analysis": {"changes": [], "matches": [], "conflicts": []}}}
            with patch.object(analyses_controller, "analysis_model", model), \
                 patch.object(analyses_controller, "run_pipeline", return_value=fake_pipeline):
                analyses_controller.run_analysis_pipeline("err-status")
            self.assertEqual(model.get_project_metadata("err-status")["status"], "error")

            ghidra_gpr = Path(record["paths"]["ghidraGpr"])
            ghidra_gpr.parent.mkdir(parents=True, exist_ok=True)
            ghidra_gpr.write_text("gpr", encoding="utf-8")
            analyses_controller._execution_lock.acquire()
            try:
                with patch.object(analyses_controller, "analysis_model", model), self.assertRaises(HTTPException) as ctx:
                    analyses_controller.send_chat_message_controller(
                        "err-status", ChatRequest(text="hola", provider="api-key", model="gpt-5")
                    )
                self.assertEqual(ctx.exception.status_code, 409)
            finally:
                analyses_controller._execution_lock.release()

    def test_final_report_shows_the_useful_trace(self):
        run = {"stop_reason": "completed", "history": [
            {"role": "user", "content": "entrada"},
            {"type": "compaction", "id": "cmp_1", "created_by": "server", "encrypted_content": "SUPER_SECRET_BLOB"},
            {"type": "function_call", "name": "get_function", "call_id": "call_1", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "call_1", "output": "resultado"},
            {"type": "message", "role": "assistant", "phase": "final_answer",
             "content": [{"type": "output_text", "text": "conclusión"}]},
        ]}
        text = final_report(run)
        for expected in ("entrada", "Compactación de contexto", "cmp_1", "get_function", "resultado", "conclusión"):
            self.assertIn(expected, text)
        self.assertNotIn("SUPER_SECRET_BLOB", text)

    def test_large_dynamic_trace_is_reduced_with_strace_summary_and_readable_via_aux_tools(self):
        from AI import REDUCED_DYNAMIC_NOTE, _reduce_dynamic_analysis
        from model_tools import aux_tools

        strace_summary = "% time     seconds  usecs/call     calls    errors syscall\n100.00    0.000100         100         1           execve\n"
        huge_trace = ("100 read(3, \"AAAA\", 4096) = 4\n" * 600) + strace_summary
        report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [],
                    "matches": [],
                    "conflicts": [],
                },
                "dynamic_analysis": {
                    "old": {
                        "status": "completed",
                        "exit_code": 0,
                        "capture_complete": True,
                        "trace": huge_trace,
                        "stdout": "x" * 5000,
                        "stderr": "",
                    },
                    "new": {
                        "status": "completed",
                        "exit_code": 0,
                        "capture_complete": True,
                        "trace": "200 execve(...) = 0\n",
                        "stdout": "ok\n",
                        "stderr": "",
                    },
                },
            },
        }

        reduced, changed = _reduce_dynamic_analysis(report, trace_token_threshold=100)
        self.assertTrue(changed)
        old_dyn = reduced["analyses"]["dynamic_analysis"]["old"]
        self.assertNotIn("trace", old_dyn)
        self.assertTrue(old_dyn["trace_omitted"])
        self.assertIn("% time", old_dyn["trace_summary"])
        self.assertTrue(old_dyn["stdout_omitted"])
        self.assertEqual(old_dyn["stdout_chars"], 5000)
        # El lado `new` pequeño se conserva íntegro
        self.assertIn("trace", reduced["analyses"]["dynamic_analysis"]["new"])

        # analyze_report pasa la nota de salida dinámica reducida y carga el informe original completo
        adapter = MagicMock()
        captured_trace = {}

        def fake_loop(**kwargs):
            captured_trace["search"] = aux_tools.search_dynamic_output("old", "trace", "execve", 10)
            captured_trace["instructions"] = kwargs["instructions"]
            captured_trace["prompt"] = json.loads(kwargs["prompt"])
            return {"history": [], "stop_reason": "completed", "iterations": {}}

        adapter.agent_loop.side_effect = fake_loop
        analyze_report(report, adapter, initial_token_threshold=10_000_000)
        self.assertIn(REDUCED_DYNAMIC_NOTE.strip(), captured_trace["instructions"])
        self.assertEqual(captured_trace["search"]["match_count"], 1)
        self.assertTrue(captured_trace["prompt"]["analyses"]["dynamic_analysis"]["old"]["stdout_omitted"])

    def test_progressive_reduction_drops_matches_before_diffs(self):
        diff = "-return 0;\n+return 1;"
        static = {
            "engine_analyses": {},
            "changes": [
                {
                    "change_id": "change_0001",
                    "type": "modified",
                    "old_function": {"name": "f", "address": "0x1", "code": "int f() { return 0; }" * 50},
                    "new_function": {"name": "f", "address": "0x2", "code": "int f() { return 1; }" * 50},
                    "diff": diff,
                }
            ],
            "matches": [{"old": f"g{i}", "new": f"g{i}", "similarity": 1.0} for i in range(400)],
            "conflicts": [],
        }
        report = {"schema_version": "3.0", "binaries": {}, "analyses": {"static_analysis": static}}
        adapter = MagicMock()
        adapter.agent_loop.return_value = {"history": [], "stop_reason": "completed", "iterations": {}}
        analyze_report(report, adapter, initial_token_threshold=4500)
        sent = json.loads(adapter.agent_loop.call_args.kwargs["prompt"])
        sent_static = sent["analyses"]["static_analysis"]
        self.assertTrue(sent_static.get("matches_omitted"))
        self.assertEqual(sent_static["changes"][0].get("diff"), diff)
        self.assertNotIn("code", sent_static["changes"][0]["new_function"])

    def test_progressive_reduction_keeps_single_deduplicated_diff_when_it_fits(self):
        from AI import _strip_change_code

        report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [
                        {
                            "change_id": "change_0001",
                            "type": "modified",
                            "aspects": ["code"],
                            "old_function": {"name": "f", "address": "0x1", "code": "int f() { return 0; }"},
                            "new_function": {"name": "f", "address": "0x2", "code": "int f() { return 1; }"},
                            "diff": "-return 0;\n+return 1;",
                            "sources": [
                                {"analysis": "SimpleDiff"},
                                {"analysis": "VersionTrackingDiff"},
                                {"analysis": "StructualGraphDiff"},
                            ],
                        }
                    ],
                    "matches": [],
                    "conflicts": [],
                }
            },
        }

        kept = _strip_change_code(report, keep_diff=True)
        change = kept["analyses"]["static_analysis"]["changes"][0]
        self.assertNotIn("code", change["old_function"])
        self.assertEqual(change["diff"], "-return 0;\n+return 1;")

        stripped = _strip_change_code(kept, keep_diff=False)
        self.assertNotIn("diff", stripped["analyses"]["static_analysis"]["changes"][0])

    def test_analyze_report_persists_instructions_and_chat_reuses_them(self):
        from pathlib import Path
        from AI import REDUCED_DYNAMIC_NOTE
        from backend.controllers.analyses_controller import send_chat_message_controller
        from backend.schemas.analyses_schema import ChatRequest

        adapter = MagicMock()
        adapter.agent_loop.return_value = {"history": [], "stop_reason": "completed", "iterations": {}}
        report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [
                        {
                            "change_id": "change_0001",
                            "type": "modified",
                            "old_function": {"name": "f", "address": "0x1", "code": "int f() { return 0; }"},
                            "new_function": {"name": "f", "address": "0x2", "code": "int f() { return 1; }"},
                        }
                    ],
                    "matches": [],
                    "conflicts": [],
                },
                "dynamic_analysis": {
                    "old": {"status": "completed", "stdout": "x" * 5000, "stderr": "", "trace": "ok\n"},
                    "new": {"status": "completed", "stdout": "ok\n", "stderr": "", "trace": "ok\n"},
                },
            },
        }
        run = analyze_report(report, adapter, initial_token_threshold=10)
        self.assertIn(REDUCED_MODE_NOTE.strip(), run["instructions"])
        self.assertIn(REDUCED_DYNAMIC_NOTE.strip(), run["instructions"])

        with tempfile.TemporaryDirectory() as tmpdir:
            model = AnalysisModel(tmpdir)
            record = model.create(
                old_filename="old.bin",
                old_bytes=b"OLD",
                new_filename="new.bin",
                new_bytes=b"NEW",
                project_name="chat-notes-test",
                engines=["SimpleDiff"],
                provider="api-key",
                model="gpt-5",
                max_iterations=4,
                decompiler_timeout=60,
                context_threshold=90000,
            )
            self.assertEqual(record["config"]["contextThreshold"], 90000)

            ghidra_gpr = Path(record["paths"]["ghidraGpr"])
            ghidra_gpr.parent.mkdir(parents=True, exist_ok=True)
            ghidra_gpr.write_text("dummy", encoding="utf-8")

            agent_json = Path(record["paths"]["agentJson"])
            agent_json.parent.mkdir(parents=True, exist_ok=True)
            agent_json.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")

            chat_adapter = MagicMock()
            chat_adapter.agent_loop.return_value = {
                "history": [{"role": "user", "content": "hola"}],
                "new_items": [{"role": "user", "content": "hola"}],
                "stop_reason": "completed",
                "iterations": {"iterations": 1, "max_iterations": 4},
            }

            with patch("backend.controllers.analyses_controller.analysis_model", model), \
                 patch("backend.controllers.analyses_controller.create_adapter", return_value=chat_adapter), \
                 patch("backend.controllers.analyses_controller.session"):
                send_chat_message_controller(
                    "chat-notes-test",
                    ChatRequest(text="¿Puedes revisar change_0001?", provider="api-key", model="gpt-5"),
                )

            sent_instructions = chat_adapter.agent_loop.call_args.kwargs["instructions"]
            self.assertEqual(sent_instructions, run["instructions"])
            saved_run = json.loads(agent_json.read_text(encoding="utf-8"))
            self.assertEqual(saved_run["instructions"], run["instructions"])

    def test_assessment_metrics_saved_in_run_and_returned_by_get_report(self):
        from pathlib import Path
        from backend.controllers.analyses_controller import get_report_controller

        sample_metrics = [
            {
                "id": "security",
                "label": "Seguridad",
                "score": 75,
                "level": "Prioridad alta",
                "tone": "warning",
                "headline": "Nueva conexión saliente",
                "summary": "Añade conexión al arrancar.",
                "evidence": "Evidencia estática · new · init · 0x1000",
            },
            {
                "id": "performance",
                "label": "Rendimiento",
                "score": None,
                "level": "Pendiente de medir",
                "tone": "neutral",
                "headline": "No medido",
                "summary": "Sin benchmark.",
                "evidence": "",
            },
        ]

        adapter = MagicMock()

        def fake_loop(**_kwargs):
            aux_tools.set_assessment_metrics(sample_metrics)
            return {
                "history": [
                    {
                        "type": "message",
                        "id": "msg_1",
                        "role": "assistant",
                        "phase": "final_answer",
                        "content": [{"type": "output_text", "text": "# Informe"}],
                    }
                ],
                "stop_reason": "completed",
                "iterations": {"iterations": 1, "max_iterations": 4},
            }

        adapter.agent_loop.side_effect = fake_loop
        report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [],
                    "matches": [],
                    "conflicts": [],
                }
            },
        }
        run = analyze_report(report, adapter)
        self.assertEqual(run["metrics"], sample_metrics)
        self.assertEqual(aux_tools.get_assessment_metrics(), [])

        with tempfile.TemporaryDirectory() as tmpdir:
            model = AnalysisModel(tmpdir)
            record = model.create(
                old_filename="old.bin",
                old_bytes=b"OLD",
                new_filename="new.bin",
                new_bytes=b"NEW",
                project_name="metrics-report-test",
                engines=["SimpleDiff"],
                provider="api-key",
                model="gpt-5",
                max_iterations=4,
            )
            agent_json = Path(record["paths"]["agentJson"])
            agent_json.parent.mkdir(parents=True, exist_ok=True)
            agent_json.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")

            with patch("backend.controllers.analyses_controller.analysis_model", model):
                response = get_report_controller("metrics-report-test")
            self.assertEqual(response["metrics"], sample_metrics)

    def test_list_and_read_json_files_for_analysis_blocks_traversal(self):
        from pathlib import Path
        from fastapi import HTTPException
        from backend.controllers.analyses_controller import (
            get_json_file_controller,
            list_json_files_controller,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            model = AnalysisModel(tmpdir)
            record = model.create(
                old_filename="old.bin",
                old_bytes=b"OLD",
                new_filename="new.bin",
                new_bytes=b"NEW",
                project_name="json-explorer-test",
                engines=["SimpleDiff"],
                provider="api-key",
                model=None,
                max_iterations=3,
            )
            project_dir = Path(record["paths"]["dir"])
            norm = project_dir / "json" / "patchlens" / "normalized.json"
            norm.parent.mkdir(parents=True, exist_ok=True)
            norm.write_text('{"schema_version": "3.0"}', encoding="utf-8")

            raw = project_dir / "json" / "ghidriff" / "SimpleDiff.ghidriff.json"
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_text('{"functions": {}}', encoding="utf-8")

            with patch("backend.controllers.analyses_controller.analysis_model", model):
                files = list_json_files_controller("json-explorer-test")
                paths = [item["path"] for item in files]
                self.assertEqual(paths[0], "json/patchlens/normalized.json")
                self.assertIn("json/ghidriff/SimpleDiff.ghidriff.json", paths)
                self.assertIn("meta.json", paths)

                resp = get_json_file_controller("json-explorer-test", "json/patchlens/normalized.json")
                self.assertEqual(json.loads(resp.body.decode("utf-8")), {"schema_version": "3.0"})

                with self.assertRaises(HTTPException) as ctx:
                    get_json_file_controller("json-explorer-test", "../outside.json")
                self.assertEqual(ctx.exception.status_code, 404)

                with self.assertRaises(HTTPException) as ctx2:
                    get_json_file_controller("json-explorer-test", "binaries/old/old.bin")
                self.assertEqual(ctx2.exception.status_code, 404)

    def test_custom_base_url_and_empty_omission_across_adapters_and_auth_model(self):
        from openai import omit
        from backend.models.auth_model import AuthModel

        session = MagicMock()
        session.access_token.return_value = "oauth-tok"
        custom_url = "https://api.abliteration.ai/v1"

        # 1. Sin OPENAI_BASE_URL se omite base_url en OpenAI(...) y se mantiene compaction
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=True), patch("AIAdapters.OpenAI") as mock_openai:
            adapter_default = APIKeyAdapter("model-a")
            self.assertIsNone(adapter_default.base_url)
            self.assertNotIn("base_url", mock_openai.call_args.kwargs)
            resp_ok = Event(status="completed", error=None, output=[], output_text="ok")
            _, req_default = self.stream(adapter_default, [Event(type="response.completed", response=resp_ok)])
            self.assertEqual(req_default.kwargs["context_management"], [{"type": "compaction"}])

        # 2. Con OPENAI_BASE_URL se pasa base_url, se omite context_management y ChatGPT OAuth sigue en OpenAI
        with patch.dict(os.environ, {"OPENAI_API_KEY": "abl-key", "OPENAI_BASE_URL": custom_url}, clear=True), patch("AIAdapters.OpenAI") as mock_openai:
            adapter_custom = create_adapter("api-key", "abliterated-model")
            self.assertEqual(adapter_custom.base_url, custom_url)
            self.assertEqual(mock_openai.call_args.kwargs["base_url"], custom_url)
            resp_ok = Event(status="completed", error=None, output=[], output_text="ok")
            _, req_custom = self.stream(adapter_custom, [Event(type="response.completed", response=resp_ok)])
            self.assertIs(req_custom.kwargs["context_management"], omit)

            adapter_oauth = create_adapter("chatgpt", "gpt-6.1-sol", session=session)
            self.assertEqual(adapter_oauth.base_url, "https://api.openai.com/v1")
            self.assertEqual(mock_openai.call_args.kwargs["base_url"], "https://api.openai.com/v1")

        # 3. AuthModel guarda/omite baseUrl en OPENAI_BASE_URL
        env_file = os.path.join(tempfile.mkdtemp(), ".env")
        with patch.dict(os.environ, {"PATCHLENS_ENV_FILE": env_file}, clear=True), patch("backend.models.auth_model.OpenAI") as mock_auth_openai:
            mock_auth_openai.return_value.__enter__.return_value.get.return_value = {"data": [{"id": "abl-1"}]}
            auth = AuthModel()
            self.assertTrue(auth.set_api_key("abl-secret", base_url=custom_url)["valid"])
            self.assertEqual(mock_auth_openai.call_args.kwargs["base_url"], custom_url)
            self.assertEqual(auth.get_api_key_status()["baseUrl"], custom_url)

            self.assertTrue(auth.set_api_key("sk-openai", base_url="   ")["valid"])
            self.assertNotIn("base_url", mock_auth_openai.call_args.kwargs)
            self.assertNotIn("OPENAI_BASE_URL", os.environ)

        # 4. Proveedores compatibles que devuelven message con phase=None completan y muestran informe
        phaseless_msg = ResponseOutputMessage(
            id="msg_compat",
            type="message",
            role="assistant",
            status="completed",
            phase=None,
            content=[ResponseOutputText(type="output_text", text="# Informe compatible", annotations=[])],
        )
        with patch("AIAdapters.OpenAI"):
            compat_adapter = ResponsesAdapter("abl-model", lambda: "k", base_url=custom_url)
        self.assertEqual(compat_adapter.classify_output(Event(output=[phaseless_msg])), "completed")
        self.assertEqual(
            AnalysisModel.extract_final_answer([phaseless_msg.model_dump(mode="json")]),
            "# Informe compatible",
        )


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.session = ChatGPTSession(self.temp.name)
        self.record = dict(client_id="issued", subject="user", access_token="old",
                           refresh_token="refresh-old", scopes=list(REQUIRED_SCOPES), expires_at=0)
        self.session._save(self.record)

    def test_refresh_rotates_credentials_and_preserves_registration(self):
        with patch("ChatGPTAuth.request_json", return_value=dict(access_token="new", refresh_token="refresh-new",
                   token_type="Bearer", expires_in=3600)) as request:
            self.assertEqual(self.session.access_token(), "new")
            self.assertEqual(request.call_args.args[1]["client_id"], "issued")
        saved = self.session._load()
        self.assertEqual(saved["refresh_token"], "refresh-new")
        self.assertEqual(saved["subject"], "user")
        self.assertEqual(stat.S_IMODE(self.session.path.stat().st_mode), 0o600)

    def test_denied_scopes_cannot_overwrite_session(self):
        with patch("ChatGPTAuth.request_json", return_value=dict(access_token="new", token_type="Bearer",
                   expires_in=3600, scope="openid")), self.assertRaises(RuntimeError):
            self.session.access_token()
        self.assertEqual(self.session._load()["access_token"], "old")

    def test_fresh_session_does_not_refresh(self):
        self.record["expires_at"] = time.time() + 3600
        self.session._save(self.record)
        with patch("ChatGPTAuth.request_json") as request:
            self.assertEqual(self.session.access_token(), "old")
            request.assert_not_called()

    def test_logout_revokes_then_removes_tokens_but_keeps_registration(self):
        with patch("ChatGPTAuth.request_json", side_effect=[
                {"revocation_endpoint": "https://auth.openai.com/revoke"}, {}]):
            self.session.logout()
        self.assertNotIn("access_token", self.session._load())
        self.assertEqual(self.session._load()["client_id"], "issued")

    def test_failed_revocation_preserves_credentials_for_retry(self):
        with patch("ChatGPTAuth.request_json", side_effect=OSError("network")), self.assertRaises(OSError):
            self.session.logout()
        self.assertEqual(self.session._load()["refresh_token"], "refresh-old")



class OAuthLoginTests(unittest.TestCase):
    def test_browser_callback_pkce_and_registration(self):
        import base64
        import hashlib
        import io
        from urllib.parse import parse_qs, urlencode, urlsplit
        with tempfile.TemporaryDirectory() as directory:
            session = ChatGPTSession(directory)
            captured = {}

            def browser(url):
                captured.update(parse_qs(urlsplit(url).query))

            def server_factory(address, handler_class):
                server = MagicMock()
                server.server_port = 54321
                server.__enter__.return_value = server

                def callback():
                    handler = object.__new__(handler_class)
                    handler.path = "/auth/callback?" + urlencode(dict(
                        state=captured["state"][0], code="code", client_id="issued"))
                    handler.send_response = MagicMock()
                    handler.send_header = MagicMock()
                    handler.end_headers = MagicMock()
                    handler.wfile = io.BytesIO()
                    handler.do_GET()
                server.handle_request.side_effect = callback
                return server

            tokens = dict(access_token="access", refresh_token="refresh", id_token="id",
                          token_type="Bearer", expires_in=3600, scope=" ".join(REQUIRED_SCOPES))
            with patch("ChatGPTAuth.HTTPServer", side_effect=server_factory), \
                 patch("ChatGPTAuth.webbrowser.open", side_effect=browser), \
                 patch("ChatGPTAuth.request_json", return_value=tokens) as request, \
                 patch.object(session, "_validate_identity", return_value={"sub": "user"}) as validate, \
                 patch("builtins.print"):
                session.login()
            exchange = request.call_args.args[1]
            challenge = base64.urlsafe_b64encode(hashlib.sha256(exchange["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            self.assertEqual(captured["code_challenge"], [challenge])
            self.assertEqual(exchange["client_id"], "issued")
            self.assertEqual(exchange["redirect_uri"], captured["redirect_uri"][0])
            validate.assert_called_once_with("id", "issued", captured["nonce"][0])
            self.assertEqual(session._load()["subject"], "user")

    def test_id_token_signature_audience_and_nonce(self):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        claims = dict(iss="https://auth.openai.com", aud="issued", sub="user", nonce="nonce",
                      iat=int(time.time()), exp=int(time.time()) + 300)
        discovery = {"issuer": "https://auth.openai.com", "jwks_uri": "https://auth.openai.com/.well-known/jwks.json"}
        with patch("ChatGPTAuth.request_json", return_value=discovery), \
             patch("jwt.PyJWKClient") as jwks:
            jwks.return_value.get_signing_key_from_jwt.return_value.key = key.public_key()
            token = jwt.encode(claims, key, algorithm="RS256")
            self.assertEqual(ChatGPTSession._validate_identity(token, "issued", "nonce")["sub"], "user")
            with self.assertRaises(RuntimeError):
                ChatGPTSession._validate_identity(token, "issued", "wrong")
            with self.assertRaises(jwt.InvalidAudienceError):
                ChatGPTSession._validate_identity(token, "other", "nonce")
            other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            with self.assertRaises(jwt.InvalidSignatureError):
                ChatGPTSession._validate_identity(jwt.encode(claims, other_key, algorithm="RS256"), "issued", "nonce")


if __name__ == "__main__":
    unittest.main()
