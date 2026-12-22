from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_auth import router as auth_router
from app.api.routes_health import router as health_router
from app.api.routes_leaderboard import router as leaderboard_router
from app.api.routes_me import router as me_router
from app.api.routes_prompts import router as prompts_router
from app.api.routes_rounds import router as rounds_router
from app.config import settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_auth_config()
    yield


app = FastAPI(title="Model Arena API", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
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
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(me_router, prefix="/api")
app.include_router(prompts_router, prefix="/api")
app.include_router(rounds_router, prefix="/api")
app.include_router(leaderboard_router, prefix="/api")
