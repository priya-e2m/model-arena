from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_admin import router as admin_router
from app.api.routes_auth import router as auth_router
from app.api.routes_health import router as health_router
from app.api.routes_insights import router as insights_router
from app.api.routes_leaderboard import router as leaderboard_router
from app.api.routes_me import router as me_router
from app.api.routes_prompts import router as prompts_router
from app.api.routes_rounds import router as rounds_router
from app.config import settings
from app.services.app_rate_limit import (
    AppRateLimitError,
    AuthRequiredError,
    apply_rate_limit_headers,
    check_global_rate_limit,
    get_client_ip,
)


def _rate_limit_response(exc: AppRateLimitError) -> JSONResponse:
    res = exc.result
    resp = JSONResponse(
        status_code=429,
        content={
            "error": "rate_limited",
            "message": "Too many requests. Please wait before trying again.",
            "scope": res.scope,
            "retry_after_seconds": res.retry_after,
            "limit": res.limit,
            "window_seconds": res.window_seconds,
        },
    )
    apply_rate_limit_headers(resp, res)
    return resp


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_auth_config()
    yield


app = FastAPI(title="Model Arena API", version="0.1.0", lifespan=lifespan)


@app.exception_handler(AppRateLimitError)
async def app_rate_limit_exception_handler(_request: Request, exc: AppRateLimitError):
    return _rate_limit_response(exc)


@app.exception_handler(AuthRequiredError)
async def auth_required_exception_handler(_request: Request, _exc: AuthRequiredError):
    return JSONResponse(
        status_code=401,
        content={"error": "auth_required", "message": "Please log in to continue."},
        headers={"WWW-Authenticate": "Bearer"},
    )


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > settings.max_request_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"error": "payload_too_large", "message": "Request body too large."},
                )
        except ValueError:
            pass

    global_rl = None
    if settings.rate_limit_enabled:
        ip = get_client_ip(request)
        try:
            global_rl = check_global_rate_limit(ip, request.url.path)
        except AppRateLimitError as exc:
            return _rate_limit_response(exc)

    response = await call_next(request)
    if global_rl is not None and "X-RateLimit-Limit" not in response.headers:
        apply_rate_limit_headers(response, global_rl)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/auth"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins() or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(me_router, prefix="/api")
app.include_router(prompts_router, prefix="/api")
app.include_router(rounds_router, prefix="/api")
app.include_router(leaderboard_router, prefix="/api")
app.include_router(insights_router, prefix="/api")
