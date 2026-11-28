"""Punto de entrada del servidor FastAPI.
Docs: http://127.0.0.1:8000/docs
"""


from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.routes.analyses import router as analyses_router
from backend.routes.auth import router as auth_router
from backend.routes.models import router as models_router
import env_store

# Clave y endpoint del proveedor api-key guardados desde la interfaz.
env_store.load_env()

app = FastAPI(
    title="PatchLens API",
    version="0.1.0",
    description="API MVC del backend de PatchLens para comparación binaria e investigación con agente.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Manejador de errores para devolver {"error": "..."}
@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth_router, prefix="/api/auth")
app.include_router(models_router, prefix="/api/models")
app.include_router(analyses_router, prefix="/api/analyses")
