import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.models.analysis_model import AnalysisModel


class DeleteAnalysisTests(unittest.TestCase):
    def test_model_deletes_project_subfolder_and_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = AnalysisModel(tmp)
            model.create(
                old_filename="old.bin",
                old_bytes=b"old",
                new_filename="new.bin",
                new_bytes=b"new",
                project_name="demo",
                engines=["SimpleDiff"],
                provider="api-key",
                model=None,
                max_iterations=2,
                decompiler_timeout=60,
            )

            self.assertTrue((Path(tmp) / "demo").is_dir())
            for bad_proj, bad_file in (("../evil", "old.bin"), ("ok", "../evil.bin")):
                with self.assertRaises(ValueError):
                    model.create(
                        old_filename=bad_file, old_bytes=b"old", new_filename="new.bin", new_bytes=b"new",
                        project_name=bad_proj, engines=["SimpleDiff"], provider="api-key", model=None, max_iterations=2,
                    )
            self.assertFalse(model.delete(".."))
            self.assertFalse(model.delete("missing"))
            self.assertTrue(model.delete("demo"))
            self.assertFalse((Path(tmp) / "demo").exists())

    def test_post_delete_endpoint_removes_project_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = AnalysisModel(tmp)
            model.create(
                old_filename="old.bin",
                old_bytes=b"old",
                new_filename="new.bin",
                new_bytes=b"new",
                project_name="sample_proj",
                engines=["SimpleDiff"],
                provider="api-key",
                model=None,
                max_iterations=2,
                decompiler_timeout=60,
            )

            client = TestClient(app)
            with patch("backend.controllers.analyses_controller.analysis_model", model):
                ok = client.post("/api/analyses/sample_proj/delete")
                self.assertEqual(ok.status_code, 200)
                self.assertEqual(ok.json(), {"deleted": True, "id": "sample_proj"})
                self.assertFalse((Path(tmp) / "sample_proj").exists())

                missing = client.post("/api/analyses/sample_proj/delete")
                self.assertEqual(missing.status_code, 404)
                self.assertIn("error", missing.json())
