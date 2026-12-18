import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow():
    return datetime.now(UTC)


def uuid_str() -> str:
    return str(uuid.uuid4())


class Prompt(Base):
    __tablename__ = "prompts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    seed_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_guidelines: Mapped[str] = mapped_column(Text, nullable=False)
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    rounds = relationship("Round", back_populates="prompt")


class Round(Base):
    __tablename__ = "rounds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    prompt_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("prompts.id"), nullable=True)
    custom_prompt_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")  # running/completed/failed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    prompt = relationship("Prompt", back_populates="rounds")
    responses = relationship("Response", back_populates="round", cascade="all, delete-orphan")
    votes = relationship("Vote", back_populates="round", cascade="all, delete-orphan")


class Response(Base):
    __tablename__ = "responses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    round_id: Mapped[str] = mapped_column(String(36), ForeignKey("rounds.id"), nullable=False, index=True)
    model_key: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_id: Mapped[str] = mapped_column(String(200), nullable=False)
    display_position: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-based
    anonymous_label: Mapped[str] = mapped_column(String(1), nullable=False)  # A/B/C
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # success/timeout/rate_limited/error/invalid_key
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    round = relationship("Round", back_populates="responses")

    __table_args__ = (
        UniqueConstraint("round_id", "display_position", name="uq_round_display_position"),
        UniqueConstraint("round_id", "anonymous_label", name="uq_round_anonymous_label"),
    )


class Vote(Base):
    __tablename__ = "votes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    round_id: Mapped[str] = mapped_column(String(36), ForeignKey("rounds.id"), nullable=False, index=True)
    evaluator_id: Mapped[str] = mapped_column(String(100), nullable=False)
    winning_response_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("responses.id"), nullable=True)
    is_tie: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    round = relationship("Round", back_populates="votes")
    winning_response = relationship("Response")

    __table_args__ = (
        UniqueConstraint("round_id", "evaluator_id", name="uq_round_evaluator"),
        CheckConstraint(
            "(is_tie = true AND winning_response_id IS NULL) OR (is_tie = false AND winning_response_id IS NOT NULL)",
            name="ck_vote_tie_consistency",
        ),
    )
