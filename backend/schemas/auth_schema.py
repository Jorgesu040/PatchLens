"""Esquemas de validación y respuesta para /api/auth/* (OpenAPI 3.1).
"""

from pydantic import BaseModel, Field


class ChatGPTAccount(BaseModel):
    logged: bool = Field(description="Indica si existe una sesión OAuth activa en .patchlens-auth.")
    expired: bool = Field(description="Indica si la sesión ha caducado y requiere iniciar sesión de nuevo.")
    expiresAt: float | None = Field(default=None, description="Timestamp Unix (segundos) de expiración.")
    email: str | None = Field(default=None, description="Correo de la cuenta asociada (si está disponible).")


class ApiKeyStatus(BaseModel):
    configured: bool
    valid: bool | None = Field(
        default=None,
        description="True/False si se ha verificado, None si no hay clave configurada.",
    )
    baseUrl: str | None = None


class AuthStatusResponse(BaseModel):
    logged: bool = Field(
        description="True si al menos un método (ChatGPT OAuth o API Key válida) está listo para usar."
    )
    account: ChatGPTAccount
    apiKey: ApiKeyStatus


class ChatGPTLoginResponse(BaseModel):
    url: str = Field(description="URL de autorización OAuth PKCE para iniciar sesión con ChatGPT.")


class LogoutResponse(BaseModel):
    completed: bool


class ApiKeyRequest(BaseModel):
    apiKey: str = Field(min_length=1, description="Clave OPENAI_API_KEY (ej. sk-proj-...).")
    baseUrl: str | None = None


class ApiKeyMutationResponse(BaseModel):
    completed: bool
    valid: bool


class DeleteApiKeyResponse(BaseModel):
    completed: bool


class ErrorResponse(BaseModel):
    error: str
