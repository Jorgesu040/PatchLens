import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import env_store
from backend.models.auth_model import AuthModel


class EnvStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / ".env"
        self.saved = {k: os.environ.pop(k, None) for k in ("OPENAI_API_KEY", "OPENAI_BASE_URL")}

    def tearDown(self):
        for key, value in self.saved.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_save_updates_and_removes_keys_keeping_other_lines(self):
        self.path.write_text("# comentario\nOTRA=1\nOPENAI_API_KEY=vieja\n", encoding="utf-8")
        env_store.save_env({"OPENAI_API_KEY": "nueva", "OPENAI_BASE_URL": "https://relay.test/v1"}, self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# comentario", text)
        self.assertIn("OTRA=1", text)
        self.assertIn("OPENAI_API_KEY=nueva", text)
        self.assertIn("OPENAI_BASE_URL=https://relay.test/v1", text)
        self.assertNotIn("vieja", text)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

        env_store.save_env({"OPENAI_API_KEY": None, "OPENAI_BASE_URL": None}, self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn("OPENAI_", text)
        self.assertIn("OTRA=1", text)

    def test_load_does_not_override_existing_environment(self):
        self.path.write_text('OPENAI_API_KEY="de-fichero"\nOPENAI_BASE_URL=https://relay.test/v1\n', encoding="utf-8")
        os.environ["OPENAI_API_KEY"] = "de-entorno"
        env_store.load_env(self.path)
        self.assertEqual(os.environ["OPENAI_API_KEY"], "de-entorno")
        self.assertEqual(os.environ["OPENAI_BASE_URL"], "https://relay.test/v1")

    def test_auth_model_persists_valid_key_and_clears_it(self):
        with patch.dict(os.environ, {"PATCHLENS_ENV_FILE": str(self.path)}), \
             patch.object(AuthModel, "fetch_models", return_value=["m"]):
            model = AuthModel()
            self.assertTrue(model.set_api_key("clave-prueba", "https://relay.test/v1")["valid"])
            self.assertIn("OPENAI_API_KEY=clave-prueba", self.path.read_text(encoding="utf-8"))

            os.environ.pop("OPENAI_API_KEY", None)
            os.environ.pop("OPENAI_BASE_URL", None)
            env_store.load_env()
            restarted = AuthModel()
            status = restarted.get_api_key_status()
            self.assertTrue(status["valid"])
            self.assertEqual(status["baseUrl"], "https://relay.test/v1")

            restarted.clear_api_key()
            self.assertNotIn("OPENAI_", self.path.read_text(encoding="utf-8"))

    def test_auth_model_does_not_persist_invalid_key(self):
        with patch.dict(os.environ, {"PATCHLENS_ENV_FILE": str(self.path)}), \
             patch.object(AuthModel, "fetch_models", side_effect=RuntimeError("401")):
            model = AuthModel()
            self.assertFalse(model.set_api_key("mala", None)["valid"])
            self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
