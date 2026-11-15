"""Ruta GET /api/models"""

from typing import Literal
from fastapi import APIRouter
from backend.controllers.models_controller import list_models_controller

router = APIRouter(tags=["models"])


@router.get("", response_model=list[str], summary="Lista los modelos disponibles para el proveedor indicado")
def get_models(provider: Literal["chatgpt", "api-key"] = "api-key") -> list[str]:
    return list_models_controller(provider)
