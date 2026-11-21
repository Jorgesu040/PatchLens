"""Comprobaciones del wrapper de análisis dinámico y numeración run-<n>."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dynamic.dynamic_controller import _next_run_dir
from model_tools import aux_tools
from model_tools.dynamic_tools import create_dynamic_runner


class DynamicRunnerWrapperTests(unittest.TestCase):
    def tearDown(self):
        aux_tools.clear_report()

    def test_next_run_dir_increments_from_existing_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs"
            self.assertEqual(_next_run_dir(runs).name, "run-1")
            (runs / "run-1").mkdir(parents=True)
            (runs / "run-3").mkdir(parents=True)
            self.assertEqual(_next_run_dir(runs).name, "run-4")

    def test_create_dynamic_runner_enforces_limits_and_internet_without_global_state(self):
        schemas, handlers = create_dynamic_runner(
            "old.elf", "new.elf", "proj",
            {"model_enabled": True, "model_allow_internet": False, "model_max_runs": 2},
        )
        self.assertEqual(len(schemas), 1)
        self.assertNotIn("allow_internet_access", schemas[0]["parameters"]["properties"])
        run_tool = handlers["run_dynamic_analysis"]

        with self.assertRaises(ValueError):
            run_tool(allow_internet_access=True)

        fake_vm_1 = {
            "old": {"variant": "old", "status": "completed", "exit_code": 0, "capture_complete": True, "trace": "t1", "stdout": "ok", "stderr": ""},
            "new": {"variant": "new", "status": "completed", "exit_code": 0, "capture_complete": True, "trace": "t2", "stdout": "ok", "stderr": ""},
        }
        fake_vm_2 = {
            "old": {"variant": "old", "status": "completed", "exit_code": 2, "capture_complete": True, "trace": "t3", "stdout": "ok2", "stderr": ""},
            "new": {"variant": "new", "status": "completed", "exit_code": 0, "capture_complete": True, "trace": "t4", "stdout": "ok2", "stderr": ""},
        }
        with patch("dynamic.dynamic_controller.run_dynamic_analysis", side_effect=[fake_vm_1, fake_vm_2]) as mock_vm:
            r1 = run_tool(prepare="echo hi", args=["a"], timeout=10)
            r2 = run_tool(timeout=10)
            self.assertEqual(r1["attempts_used"], 1)
            self.assertEqual(r2["attempts_remaining"], 0)
            self.assertEqual(mock_vm.call_count, 2)
            self.assertEqual([r["run_id"] for r in aux_tools.list_dynamic_runs()], ["run-1", "run-2"])
            self.assertEqual(aux_tools.read_dynamic_output("old", "trace", 1, 10, run="run-1")["content"], "t1")
            self.assertEqual(aux_tools.read_dynamic_output("old", "trace", 1, 10)["content"], "t3")
            saved_runs = aux_tools.get_dynamic_runs()
            self.assertEqual(saved_runs["run-1"]["scenario"]["prepare"], "echo hi")
            aux_tools.clear_report()
            aux_tools.load_report({
                "analyses": {
                    "static_analysis": {"changes": []},
                    "dynamic_runs": saved_runs,
                }
            })
            self.assertEqual([r["run_id"] for r in aux_tools.list_dynamic_runs()], ["run-1", "run-2"])
            with self.assertRaises(RuntimeError):
                run_tool(timeout=10)


if __name__ == "__main__":
    unittest.main()
