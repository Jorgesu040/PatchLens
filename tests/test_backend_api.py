"""Pruebas de humo de la API: rutas, validación de entrada y errores, sin Ghidra ni modelo."""

import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.models.analysis_model import AnalysisModel

CONTROLLER = "backend.controllers.analyses_controller"


class ApiSmokeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch(f"{CONTROLLER}.analysis_model", AnalysisModel(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(app)

    def _create(self, **fields):
        files = {"old": ("old.bin", fields.pop("old", b"old")), "new": ("new.bin", fields.pop("new", b"new"))}
        data = {"engines": ["SimpleDiff"], **fields}
        return self.client.post("/api/analyses", files=files, data=data)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual((response.status_code, response.json()), (200, {"status": "ok"}))

    def test_empty_list(self):
        self.assertEqual(self.client.get("/api/analyses").json(), [])

    def test_unknown_analysis_returns_404_with_error_field(self):
        for path in ("/api/analyses/missing/report", "/api/analyses/missing/traces", "/api/analyses/missing/json-files"):
            with self.subTest(path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 404)
                self.assertIn("error", response.json())

    def test_create_rejects_invalid_input(self):
        cases = {
            "binario vacío": {"old": b""},
            "motor desconocido": {"engines": ["NoExiste"]},
            "JSON dinámico inválido": {"dynamic_analysis": "{no-json"},
            "JSON dinámico no objeto": {"dynamic_analysis": "[1, 2]"},
        }
        for name, fields in cases.items():
            with self.subTest(name):
                self.assertEqual(self._create(**fields).status_code, 400)
        self.assertEqual(self.client.get("/api/analyses").json(), [])

    def test_create_queues_pipeline_and_blocks_a_second_run(self):
        # El pipeline simulado no libera el bloqueo: se usa uno propio para no afectar a otras pruebas.
        with patch(f"{CONTROLLER}._execution_lock", threading.Lock()), \
                patch(f"{CONTROLLER}.run_analysis_pipeline") as pipeline:
            response = self._create(project_name="demo")
            second = self._create(project_name="otro")
        self.assertEqual(response.status_code, 201)
        pipeline.assert_called_once()
        self.assertEqual(second.status_code, 409)
        self.assertEqual([a["id"] for a in self.client.get("/api/analyses").json()], ["demo"])

    def test_auth_status_without_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            response = self.client.get("/api/auth/status")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["apiKey"]["configured"])


if __name__ == "__main__":
    unittest.main()
