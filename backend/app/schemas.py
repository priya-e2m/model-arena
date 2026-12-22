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


VoteChoice = Literal["A", "B", "C", "tie", "none"]
AgreementStatus = Literal["same", "different", "unavailable"]


class VoteCreate(BaseModel):
    evaluator_id: str = Field(min_length=1, max_length=100)
    choice: VoteChoice | None = None
    winning_response_id: str | None = None
    is_tie: bool = False
    is_negative: bool = False

    @model_validator(mode="after")
    def validate_vote(self):
        if self.choice is not None:
            if self.choice in ("tie", "none") and self.winning_response_id:
                raise ValueError("winning_response_id must be null for tie or none")
            return self
        choices = sum([bool(self.winning_response_id), self.is_tie, self.is_negative])
        if choices != 1:
            raise ValueError("Choose exactly one of: a winning response, a tie, or a negative vote")
        return self


class RevealedResponseOut(BaseModel):
    response_id: str
    anonymous_label: str
    display_position: int
    model_key: str
    provider: str
    vendor: str | None = None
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


class JudgeVerdictOut(BaseModel):
    judge_provider: str
    judge_model_id: str
    status: str
    choice: VoteChoice | None = None
    winning_response_id: str | None = None
    reasoning: str | None = None
    error_message: str | None = None
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost: float | None = None


class VoteResultOut(BaseModel):
    round_id: str
    category: Category
    prompt_text: str
    choice: VoteChoice
    your_vote_response_id: str | None = None
    is_tie: bool = False
    is_negative: bool = False
    responses: list[RevealedResponseOut]
    judge_verdict: JudgeVerdictOut | None = None
    agreement: AgreementStatus = "unavailable"


class RoundHistoryOut(BaseModel):
    id: str
    category: Category
    prompt_text: str
    status: str
    created_at: datetime
    voted: bool
    response_count: int
    success_count: int
    human_choice: str | None = None
    judge_choice: str | None = None
    agreement: str = "unavailable"


class LeaderboardRowOut(BaseModel):
    model_key: str
    provider: str
    vendor: str | None = None
    model_id: str
    display_name: str
    evaluated_rounds: int
    wins: int
    win_rate: float
    judge_evaluated_rounds: int = 0
    judge_wins: int = 0
    judge_win_rate: float = 0.0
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
    tie_rounds: int = 0
    negative_rounds: int = 0
    note: str = "Main quality metrics use only complete 3-model voted rounds. Failures are tracked separately."


class CategoryAgreementOut(BaseModel):
    category: Category
    comparable_rounds: int
    agreements: int
    agreement_rate: float


class ComparisonModelRowOut(BaseModel):
    model_key: str
    display_name: str
    human_evaluated_rounds: int
    human_wins: int
    human_win_rate: float
    judge_evaluated_rounds: int
    judge_wins: int
    judge_win_rate: float


class ComparisonRoundOut(BaseModel):
    round_id: str
    category: Category
    prompt_text: str
    created_at: datetime
    human_pick: VoteChoice
    human_model_key: str | None = None
    judge_pick: VoteChoice | None = None
    judge_model_key: str | None = None
    judge_model_id: str | None = None
    judge_reasoning: str | None = None
    agreement: AgreementStatus
    responses: list[RevealedResponseOut] = []


class LeaderboardComparisonOut(BaseModel):
    category: Category | None = None
    overall_comparable_rounds: int
    overall_agreements: int
    overall_agreement_rate: float
    per_category_agreement: list[CategoryAgreementOut]
    models: list[ComparisonModelRowOut]
    rounds: list[ComparisonRoundOut]
