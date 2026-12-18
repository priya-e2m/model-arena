from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Category = Literal["ad_copy", "summarization", "data_extraction", "coding", "reasoning"]
ResponseStatus = Literal["success", "timeout", "rate_limited", "error", "invalid_key"]


class PromptOut(BaseModel):
    id: str
    title: str
    category: Category
    prompt_text: str
    evaluation_guidelines: str
    is_seeded: bool


class RoundCreate(BaseModel):
    category: Category
    prompt_id: str | None = None
    custom_prompt_text: str | None = None

    @model_validator(mode="after")
    def validate_input(self):
        text = (self.custom_prompt_text or "").strip()
        if not self.prompt_id and not text:
            raise ValueError("Either prompt_id or custom_prompt_text is required")
        if self.custom_prompt_text is not None:
            self.custom_prompt_text = text
        return self


class AnonResponseOut(BaseModel):
    response_id: str
    anonymous_label: str
    display_position: int
    text: str | None = None
    status: ResponseStatus
    error_message: str | None = None


class RoundCreatedOut(BaseModel):
    round_id: str
    category: Category
    prompt_text: str
    evaluation_guidelines: str
    responses: list[AnonResponseOut]
    all_failed: bool = False
    message: str | None = None


class VoteCreate(BaseModel):
    evaluator_id: str = Field(min_length=1, max_length=100)
    winning_response_id: str | None = None
    is_tie: bool = False

    @model_validator(mode="after")
    def validate_vote(self):
        if self.is_tie and self.winning_response_id:
            raise ValueError("winning_response_id must be null for a tie")
        if not self.is_tie and not self.winning_response_id:
            raise ValueError("winning_response_id is required unless is_tie is true")
        return self


class RevealedResponseOut(BaseModel):
    response_id: str
    anonymous_label: str
    display_position: int
    model_key: str
    provider: str
    model_id: str
    text: str | None = None
    status: ResponseStatus
    error_message: str | None = None
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    actual_cost: float | None = None
    estimated_cost: float | None = None
    is_winner: bool = False


class VoteResultOut(BaseModel):
    round_id: str
    category: Category
    prompt_text: str
    your_vote_response_id: str | None = None
    is_tie: bool = False
    responses: list[RevealedResponseOut]


class RoundHistoryOut(BaseModel):
    id: str
    category: Category
    prompt_text: str
    status: str
    created_at: datetime
    voted: bool
    response_count: int
    success_count: int


class LeaderboardRowOut(BaseModel):
    model_key: str
    provider: str
    model_id: str
    display_name: str
    evaluated_rounds: int
    wins: int
    win_rate: float
    avg_latency_ms: float | None = None
    avg_estimated_cost: float | None = None
    avg_actual_cost: float | None = None
    success_rate: float
    failure_count: int
    timeout_count: int
    success_count: int
    total_responses: int


class LeaderboardOut(BaseModel):
    category: Category | None = None
    rows: list[LeaderboardRowOut]
    note: str = "Main quality metrics use only complete 3-model voted rounds. Failures are tracked separately."
