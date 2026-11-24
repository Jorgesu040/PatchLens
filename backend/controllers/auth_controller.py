"""Controlador de autenticación (/api/auth/*) """

from fastapi import HTTPException
from backend.models.auth_model import auth_model
from backend.schemas.auth_schema import ApiKeyRequest


def get_auth_status_controller() -> dict:
    """Devuelve el estado actual de autenticación (GET /api/auth/status)."""
    return auth_model.get_status()    



def login_chatgpt_controller() -> dict:
    """Inicia el flujo OAuth PKCE de ChatGPT (POST /api/auth/chatgpt/login)."""
    try:
        return auth_model.login_chatgpt()
    except TimeoutError as e:
        raise HTTPException(status_code=408, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=401, detail=str(e))


def logout_chatgpt_controller() -> dict:
    """Cierra y revoca la sesión de ChatGPT (POST /api/auth/chatgpt/logout)."""
    return auth_model.logout_chatgpt()    

def set_api_key_controller(body: ApiKeyRequest) -> dict:
    """Guarda y valida la OPENAI_API_KEY y opcionalmente OPENAI_BASE_URL (PUT /api/auth/api-key)."""
    return auth_model.set_api_key(body.apiKey, body.baseUrl)


def clear_api_key_controller() -> dict:
    """Elimina la OPENAI_API_KEY configurada (DELETE /api/auth/api-key)."""
    return auth_model.clear_api_key()
