"""FastAPI application entry point.

Phase 0: only a health endpoint. Routes are added per phase. Security posture
(strict CORS, rate limiting, no stack traces) is wired here and inherited by all
routers.
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.gateway import routes as gateway_routes
from app.gateway import ui_render

settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])

app = FastAPI(
    title="Secure CS Copilot (DEMO)",
    version="0.1.0",
    # No interactive docs leaking schema in a served demo is fine to keep, but
    # we disable the debug-y redoc to minimize surface area.
    redoc_url=None,
)
app.state.limiter = limiter

# Strict CORS — only the Vite dev origin, never a wildcard (§0.5).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RateLimitExceeded)
async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(status_code=429, content={"detail": "rate limit exceeded"})


@app.exception_handler(Exception)
async def _no_stack_trace(request: Request, exc: Exception) -> JSONResponse:
    # Never leak stack traces in API responses (§0.5).
    return JSONResponse(status_code=500, content={"detail": "internal error"})


@app.get("/health")
@limiter.limit("60/minute")
async def health(request: Request) -> dict[str, object]:
    return {"status": "ok", "mock_mode": settings.mock_mode}


app.include_router(gateway_routes.register(limiter))
app.include_router(ui_render.register(limiter))
