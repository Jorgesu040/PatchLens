"""Comprobaciones de cálculo y límites de la herramienta del agente."""

import unittest

from model_tools.aux_tools import (
    clear_report,
    evaluate_expression,
    get_assessment_metrics,
    get_change_code,
    load_report,
    read_dynamic_output,
    search_dynamic_output,
    set_assessment_metrics,
)


class EvaluateExpressionTests(unittest.TestCase):
    def test_address_and_mask_operations(self):
        for expression, expected_int, expected_hex in (
            ("0x13bce8 - 0x19d98", 0x121F50, "0x121f50"),
            ("(0x135510 - (-0x67d8)) + 0x2f0", 0x13BFD8, "0x13bfd8"),
            ("(0xff << 8) | 0x12", 0xFF12, "0xff12"),
            ("~0xff & 0xffff", 0xFF00, "0xff00"),
            ("0b1010 | 0b0101", 0xF, "0xf"),
        ):
            with self.subTest(expression=expression):
                output = evaluate_expression(expression)
                self.assertEqual(output["result"], expected_int)
                self.assertEqual(output["hex"], expected_hex)

    def test_exact_integer_division_above_float_precision(self):
        output = evaluate_expression("18014398509481986 // 2")
        self.assertEqual(output["result"], 9007199254740993)
        self.assertEqual(output["hex"], "0x20000000000001")

    def test_float_results_have_no_hex(self):
        for expression, expected in (("1 / 4", 0.25), ("1.5 * 2", 3.0)):
            with self.subTest(expression=expression):
                output = evaluate_expression(expression)
                self.assertEqual(output["result"], expected)
                self.assertIsNone(output["hex"])

    def test_only_numeric_expressions(self):
        for expression in ("__import__('os').getcwd()", "(1).__class__", "True", "[1]", "2 ** 10"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    evaluate_expression(expression)

    def test_invalid_arithmetic_and_resource_limits(self):
        with self.assertRaises(ZeroDivisionError):
            evaluate_expression("1 / 0")
        for expression in ("1 << 1000000", "1 << -1", "1e309", "1 + " * 300 + "1", "1+" * 100 + "1", "(1 << 3000) << 2000"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    evaluate_expression(expression)


class GetChangeCodeTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {
                "static_analysis": {
                    "engine_analyses": {},
                    "changes": [
                        {
                            "change_id": "change_0001",
                            "type": "modified",
                            "old_function": {"name": "foo", "address": "00101000", "code": "int foo() { return 1; }"},
                            "new_function": {"name": "foo", "address": "00101010", "code": "int foo() { return 2; }"},
                            "diff": "-return 1;\n+return 2;",
                            "sources": [
                                {"analysis": "SimpleDiff", "json_path": "$.functions.modified[0]"},
                                {"analysis": "VersionTrackingDiff", "json_path": "$.functions.modified[0]"},
                            ],
                        },
                        {
                            "change_id": "change_0002",
                            "type": "added",
                            "old_function": None,
                            "new_function": {"name": "bar", "address": "00102000", "code": "void bar() {}"},
                        },
                        {
                            "change_id": "change_0003",
                            "type": "deleted",
                            "old_function": {"name": "baz", "address": "00103000", "code": "void baz() {}"},
                            "new_function": None,
                        },
                    ],
                    "matches": [],
                    "conflicts": [],
                },
            },
        }
        load_report(self.report)
        self.addCleanup(clear_report)

    def test_returns_old_and_new_code_for_modified_change(self):
        result = get_change_code("change_0001")
        self.assertEqual(result, {
            "change_id": "change_0001",
            "old_code": "int foo() { return 1; }",
            "new_code": "int foo() { return 2; }",
            "diff": "-return 1;\n+return 2;",
            "sources": [
                {"analysis": "SimpleDiff", "json_path": "$.functions.modified[0]"},
                {"analysis": "VersionTrackingDiff", "json_path": "$.functions.modified[0]"},
            ],
        })

    def test_returns_none_on_missing_side_for_added_and_deleted(self):
        added = get_change_code("change_0002")
        self.assertIsNone(added["old_code"])
        self.assertEqual(added["new_code"], "void bar() {}")

        deleted = get_change_code("change_0003")
        self.assertEqual(deleted["old_code"], "void baz() {}")
        self.assertIsNone(deleted["new_code"])

    def test_rejects_unknown_change_or_unloaded_report(self):
        with self.assertRaises(ValueError):
            get_change_code("change_9999")
        clear_report()
        with self.assertRaises(RuntimeError):
            get_change_code("change_0001")


class DynamicOutputToolsTests(unittest.TestCase):
    def setUp(self):
        self.report = {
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
                        "trace": "\n".join([
                            '100 execve("/home/patchlens/jobs/target.elf", ...) = 0',
                            '100 openat(AT_FDCWD, "sample.xml", O_RDONLY) = 3',
                            '100 read(3, "<root/>", 4096) = 7',
                            '100 exit_group(0) = ?',
                        ]),
                        "stdout": "line1\nline2\nline3",
                        "stderr": "",
                    },
                    "new": {
                        "status": "completed",
                        "exit_code": 1,
                        "capture_complete": True,
                        "trace": '200 openat(AT_FDCWD, "missing.txt", O_RDONLY) = -1 ENOENT',
                        "stdout": "",
                        "stderr": "error: missing.txt",
                    },
                },
            },
        }
        load_report(self.report)
        self.addCleanup(clear_report)

    def test_read_dynamic_output_paginates_lines(self):
        page1 = read_dynamic_output("old", "trace", start_line=1, limit=2)
        self.assertEqual(page1["total_lines"], 4)
        self.assertEqual(page1["start_line"], 1)
        self.assertEqual(page1["end_line"], 2)
        self.assertTrue(page1["truncated"])
        self.assertIn("sample.xml", page1["content"])

        page2 = read_dynamic_output("old", "trace", start_line=3, limit=10)
        self.assertEqual(page2["end_line"], 4)
        self.assertFalse(page2["truncated"])
        self.assertIn("exit_group(0)", page2["content"])

    def test_search_dynamic_output_is_case_insensitive_and_reports_truncation(self):
        res = search_dynamic_output("new", "trace", query="enoent", limit=10)
        self.assertEqual(res["match_count"], 1)
        self.assertFalse(res["truncated"])
        self.assertEqual(res["matches"][0]["line"], 1)

        truncated = search_dynamic_output("old", "stdout", query="line", limit=2)
        self.assertEqual(truncated["match_count"], 3)
        self.assertTrue(truncated["truncated"])
        self.assertEqual(len(truncated["matches"]), 2)

    def test_rejects_invalid_args_missing_dynamic_or_unloaded_report(self):
        with self.assertRaises(ValueError):
            read_dynamic_output("other", "trace", start_line=1, limit=10)
        with self.assertRaises(ValueError):
            read_dynamic_output("old", "trace", start_line=0, limit=10)
        with self.assertRaises(ValueError):
            search_dynamic_output("old", "trace", query="   ", limit=10)

        load_report({
            "schema_version": "3.0",
            "binaries": {},
            "analyses": {"static_analysis": {"engine_analyses": {}, "changes": [], "matches": [], "conflicts": []}},
        })
        with self.assertRaises(ValueError):
            read_dynamic_output("old", "trace", start_line=1, limit=10)

        clear_report()
        with self.assertRaises(RuntimeError):
            search_dynamic_output("old", "trace", query="openat", limit=10)


class AssessmentMetricsToolsTests(unittest.TestCase):
    def tearDown(self):
        clear_report()

    def test_set_and_get_assessment_metrics_with_nullable_score(self):
        payload = [
            {
                "id": "security",
                "label": "Seguridad",
                "score": 75,
                "level": "Prioridad alta",
                "tone": "warning",
                "headline": "Nueva conexión saliente",
                "summary": "La versión nueva abre una conexión durante el arranque.",
                "evidence": "Evidencia estática · new · iniciar_sesion · 0x00102340",
            },
            {
                "id": "performance",
                "label": "Rendimiento",
                "score": None,
                "level": "Pendiente de medir",
                "tone": "neutral",
                "headline": "Sin medición dinámica",
                "summary": "No se ejecutó un escenario de carga.",
                "evidence": "",
            },
        ]
        result = set_assessment_metrics(payload)
        self.assertEqual(result["saved"], 2)
        self.assertEqual(get_assessment_metrics(), payload)

        clear_report()
        self.assertEqual(get_assessment_metrics(), [])

    def test_rejects_invalid_metrics(self):
        base = {
            "id": "security",
            "label": "Seguridad",
            "score": 50,
            "level": "Impacto medio",
            "tone": "info",
            "headline": "Titular",
            "summary": "Resumen",
            "evidence": "",
        }
        with self.assertRaises(ValueError):
            set_assessment_metrics([])
        with self.assertRaises(ValueError):
            set_assessment_metrics([{**base, "score": 101}])
        with self.assertRaises(ValueError):
            set_assessment_metrics([{**base, "score": True}])
        with self.assertRaises(ValueError):
            set_assessment_metrics([{**base, "tone": "purple"}])
        with self.assertRaises(ValueError):
            set_assessment_metrics([base, base])


if __name__ == "__main__":
    unittest.main()
