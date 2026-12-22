import json

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    log_level: str = "info"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/model_arena"
    allowed_origins: str = "http://localhost:5173"

    provider_timeout_seconds: float = 30.0
    max_prompt_length: int = 6000
    force_timeout_model_key: str = ""
    force_error_model_key: str = ""

    google_api_key: str = ""
    groq_api_key: str = ""
    mistral_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_http_referer: str = "http://localhost:5173"
    openrouter_x_title: str = "Model Arena"
    openrouter_reasoning_json: str = '{"effort":"medium"}'

    judge_provider: str = "openrouter"
    judge_model: str = "nvidia/nemotron-3.5-lightning:free"
    judge_timeout_seconds: float = 30.0
    include_demo_data: bool = True
    cost_simulator_enabled: bool = False

    access_key: str = ""
    rate_limit_per_minute: int = 60

    auth_enabled: bool = False
    jwt_secret: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False

    rate_limit_enabled: bool = False
    public_leaderboard: bool = True
    trusted_proxy_count: int = 0
    redis_url: str | None = None
    lockout_attempts: int = 5
    lockout_minutes: int = 15
    max_request_bytes: int = 1048576
    max_prompt_chars: int = 4000

    models_json: str = Field(
        default='[{"key":"openrouter-nemotron-3-ultra","display_name":"NVIDIA Nemotron 3 Ultra","vendor":"NVIDIA","provider":"openrouter","model_id":"nvidia/nemotron-3-ultra-550b-a55b:free","price_input_per_mtok":0.0,"price_output_per_mtok":0.0,"timeout_seconds":60.0,"enabled":true},{"key":"openrouter-nemotron-nano","display_name":"NVIDIA Nemotron 3 Nano","vendor":"NVIDIA","provider":"openrouter","model_id":"nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free","price_input_per_mtok":0.0,"price_output_per_mtok":0.0,"timeout_seconds":45.0,"enabled":true},{"key":"openrouter-liquid-lfm3","display_name":"Liquid LFM3-1.7B","vendor":"Liquid AI","provider":"openrouter","model_id":"liquid/lfm-3-1.7b:free","price_input_per_mtok":0.0,"price_output_per_mtok":0.0,"timeout_seconds":30.0,"enabled":true}]'
    )

    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    def model_configs(self) -> list[dict]:
        data = json.loads(self.models_json)
        if not isinstance(data, list):
            raise ValueError("MODELS_JSON must be a JSON array")
        return [m for m in data if m.get("enabled", True)]

    def validate_auth_config(self) -> None:
        if self.auth_enabled and (not self.jwt_secret or len(self.jwt_secret) < 32):
            raise RuntimeError("AUTH_ENABLED=true requires JWT_SECRET to be at least 32 characters long.")


settings = Settings()
