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
    use_dummy_providers: bool = True
    force_timeout_model_key: str = ""
    force_error_model_key: str = ""

    google_api_key: str = ""
    groq_api_key: str = ""

    access_key: str = ""
    rate_limit_per_minute: int = 60

    models_json: str = Field(
        default='[{"key":"google-gemini-mock","display_name":"Gemini Flash (mock)","provider":"google","model_id":"gemini-1.5-flash","price_input_per_mtok":0.075,"price_output_per_mtok":0.30,"enabled":true},{"key":"groq-llama-mock","display_name":"Llama 3.3 70B (mock)","provider":"groq","model_id":"llama-3.3-70b-versatile","price_input_per_mtok":0.59,"price_output_per_mtok":0.79,"enabled":true},{"key":"groq-qwen-mock","display_name":"Qwen QwQ 32B (mock)","provider":"groq","model_id":"qwen-qwq-32b","price_input_per_mtok":0.29,"price_output_per_mtok":0.39,"enabled":true}]'
    )

    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    def model_configs(self) -> list[dict]:
        data = json.loads(self.models_json)
        if not isinstance(data, list):
            raise ValueError("MODELS_JSON must be a JSON array")
        return [m for m in data if m.get("enabled", True)]


settings = Settings()
