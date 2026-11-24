"""Controlador del catálogo de modelos (/api/models/*) """

from fastapi import HTTPException

from backend.models.auth_model import auth_model


def list_models_controller(provider: str = "api-key") -> list[str]:
    """Obtiene los slugs de los modelos disponibles para `provider` ('chatgpt' | 'api-key')."""
    try:
        credential = auth_model.get_credential(provider)
        return auth_model.fetch_models(credential, auth_model.get_base_url(provider))
    except Exception as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
