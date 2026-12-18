from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_health import router as health_router
from app.api.routes_leaderboard import router as leaderboard_router
from app.api.routes_prompts import router as prompts_router
from app.api.routes_rounds import router as rounds_router
from app.config import settings

app = FastAPI(title="Model Arena API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins() or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(prompts_router, prefix="/api")
app.include_router(rounds_router, prefix="/api")
app.include_router(leaderboard_router, prefix="/api")
