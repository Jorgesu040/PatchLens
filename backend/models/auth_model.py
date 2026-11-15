"""Modelo de autenticación y credenciales.

- `AuthModel` encapsula:
  1. La sesión OAuth local de ChatGPT (`ChatGPTSession` de `ChatGPTAuth.py`).
  2. La `OPENAI_API_KEY` en el entorno del proceso y su validación contra OpenAI.
"""

import os
from queue import Queue
import threading
import time
from typing import Any
import jwt

from openai import OpenAI
from ChatGPTAuth import ChatGPTSession



class AuthModel:
    """Gestiona el estado de ChatGPT OAuth y de OPENAI_API_KEY."""

    def __init__(self) -> None:
        self.session = ChatGPTSession()
        self._api_key_valid: bool | None = None

    def get_chatgpt_account(self) -> dict[str, Any]:
        """Lee `.patchlens-auth/default.json` y devuelve el estado `ChatGPTAccount`."""
        record = self.session._load()
        logged = bool(record.get("access_token"))
        expires_at = record.get("expires_at")
        expired = bool(logged and expires_at is not None and float(expires_at) <= time.time())
        id_token = record.get("id_token")
        claims = (
            jwt.decode(id_token, algorithms=["RS256"], options={"verify_signature": False})
            if id_token
            else {}
        )
        return {
            "logged": logged,
            "expired": expired,
            "expiresAt": float(expires_at) if expires_at is not None else None,
            "email": claims.get("email"),
        }

    def get_api_key_status(self) -> dict[str, Any]:
        """Devuelve si hay `OPENAI_API_KEY` configurada y si fue validada."""
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not key:
            return {"configured": False, "valid": None}
        return {"configured": True, "valid": self._api_key_valid}

    def get_status(self) -> dict[str, Any]:
        """Construye el objeto completo `AuthStatusResponse`."""
        account = self.get_chatgpt_account()
        api_key = self.get_api_key_status()
        ready = (account["logged"] and not account["expired"]) or bool(api_key["valid"])
        return {
            "logged": ready,
            "account": account,
            "apiKey": api_key,
        }

    def login_chatgpt(self) -> dict[str, Any]:
        """Inicia el servidor OAuth PKCE sin abrir navegador y devuelve la URL de autorización."""
        url_queue: Queue[str] = Queue(maxsize=1)
        threading.Thread(
            target=self.session.login,
            kwargs={"open_browser": False, "on_url": url_queue.put},
            daemon=True,
        ).start()
        return {"url": url_queue.get(timeout=5)}

    def logout_chatgpt(self) -> dict[str, Any]:
        """Cierra, revoca la sesión de ChatGPT y limpia el registro del cliente."""
        self.session.logout()
        self.session.path.unlink(missing_ok=True)
        (self.session.directory / "host.json").unlink(missing_ok=True)
        return {"completed": True}

    @staticmethod
    def fetch_models(credential: str) -> list[str]:
        """Consulta `/models` en OpenAI con la credencial dada y devuelve los slugs visibles."""
        with OpenAI(
            api_key=credential,
            base_url="https://api.openai.com/v1",
            timeout=15,
            max_retries=0,
        ) as client:
            catalog = client.get("/models", cast_to=dict)
            raw_models = catalog.get("models", catalog.get("data", []))
            return [
                model.get("slug", model.get("id"))
                for model in raw_models
                if model.get("visibility", "list") == "list"
            ]

    def set_api_key(self, api_key: str) -> dict[str, Any]:
        """Comprueba la clave contra `/models` de OpenAI y la guarda en `OPENAI_API_KEY`."""
        try:
            self.fetch_models(api_key)
            valid = True
        except Exception:
            valid = False

        os.environ["OPENAI_API_KEY"] = api_key
        self._api_key_valid = valid
        return {"completed": True, "valid": valid}

    def clear_api_key(self) -> dict[str, Any]:
        """Elimina `OPENAI_API_KEY` del entorno del proceso."""
        os.environ.pop("OPENAI_API_KEY", None)
        self._api_key_valid = None
        return {"completed": True}

    def get_credential(self, provider: str) -> str:
        """Obtiene el token o API key para consultar el catálogo de modelos."""
        if provider == "chatgpt":
            return self.session.access_token()
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not key:
            raise ValueError("No hay OPENAI_API_KEY configurada.")
        return key


auth_model = AuthModel()
