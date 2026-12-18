import os

import pytest
from fastapi.testclient import TestClient

# Configure test env before importing app modules
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///./test.db")
os.environ.setdefault("USE_DUMMY_PROVIDERS", "true")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:5173")

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Prompt  # noqa: E402
from app.providers.base import GenerateResult, LLMProvider  # noqa: E402


class _MockArenaProvider(LLMProvider):
    def __init__(self, model_key: str, display_name: str, provider_name: str, model_id: str) -> None:
        self.model_key = model_key
        self.display_name = display_name
        self.provider_name = provider_name
        self.model_id = model_id
        self.price_input_per_mtok = 0.0
        self.price_output_per_mtok = 0.0

    async def generate(self, *, prompt: str, system_prompt: str, temperature: float, max_tokens: int, timeout_s: float) -> GenerateResult:
        return GenerateResult(
            text="Mocked anonymous answer.",
            latency_ms=25,
            input_tokens=20,
            output_tokens=10,
            actual_cost=0.0,
            estimated_cost=0.0,
            status="success",
            model_id=self.model_id,
            provider=self.provider_name,
        )


@pytest.fixture(autouse=True)
def mock_providers(monkeypatch):
    providers = [
        _MockArenaProvider("openrouter-nemotron-3-ultra", "NVIDIA Nemotron 3 Ultra", "openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
        _MockArenaProvider("openrouter-glm-5.3", "GLM 5.3", "openrouter", "z-ai/glm-5.3:free"),
        _MockArenaProvider("openrouter-liquid-lfm3", "Liquid LFM3-1.7B", "openrouter", "liquid/lfm-3-1.7b:free"),
    ]
    monkeypatch.setattr("app.services.arena_runner.get_configured_providers", lambda: providers)


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def seed_one_prompt(db, *, title="Test Prompt", category="reasoning", prompt_text="What is 2+2? Show steps."):
    p = Prompt(
        seed_key=f"test_{title.lower().replace(' ', '_')}",
        title=title,
        category=category,
        prompt_text=prompt_text,
        evaluation_guidelines="Logical consistency and correct final answer.",
        is_seeded=True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p
