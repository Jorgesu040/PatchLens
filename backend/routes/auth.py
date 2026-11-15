"""Rutas de /api/auth/* """

from fastapi import APIRouter
from backend.controllers.auth_controller import (
    clear_api_key_controller,
    get_auth_status_controller,
    login_chatgpt_controller,
    logout_chatgpt_controller,
    set_api_key_controller,
)
from backend.schemas.auth_schema import (
    ApiKeyMutationResponse,
    ApiKeyRequest,
    AuthStatusResponse,
    ChatGPTLoginResponse,
    DeleteApiKeyResponse,
    LogoutResponse,
)

router = APIRouter(tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse)
def get_status() -> dict:
    return get_auth_status_controller()


@router.post("/chatgpt/login", response_model=ChatGPTLoginResponse)
def login_chatgpt() -> dict:
    return login_chatgpt_controller()


@router.post("/chatgpt/logout", response_model=LogoutResponse)
def logout_chatgpt() -> dict:
    return logout_chatgpt_controller()


@router.put("/api-key", response_model=ApiKeyMutationResponse)
def put_api_key(body: ApiKeyRequest) -> dict:
    return set_api_key_controller(body)


@router.delete("/api-key", response_model=DeleteApiKeyResponse)
def delete_api_key() -> dict:
    return clear_api_key_controller()
