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
