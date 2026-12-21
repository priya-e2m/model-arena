from __future__ import annotations

import os

from app.config import settings
from app.providers.base import LLMProvider
from app.providers.dummy import DummyProvider
from app.providers.openrouter import OpenRouterProvider
from app.providers.real_providers import GoogleGeminiProvider, GroqProvider


def get_configured_providers() -> list[LLMProvider]:
    providers: list[LLMProvider] = []
    use_dummy = os.getenv("USE_DUMMY_PROVIDERS", "").strip().lower() in ("1", "true", "yes")
    force_timeout = settings.force_timeout_model_key.strip()
    force_error = settings.force_error_model_key.strip()
    for m in settings.model_configs():
        key = m["key"]
        common = dict(
            model_key=key,
            display_name=m.get("display_name", key),
            model_id=m["model_id"],
            price_input_per_mtok=float(m.get("price_input_per_mtok", 0.0)),
            price_output_per_mtok=float(m.get("price_output_per_mtok", 0.0)),
        )
        provider_name = m["provider"].lower()
        if use_dummy:
            providers.append(
                DummyProvider(
                    provider=provider_name,
                    force_timeout=(key == force_timeout),
                    force_error=(key == force_error),
                    **common,
                )
            )
            continue
        if provider_name == "openrouter":
            env_name = m.get("api_key_env", "")
            resolved_key = (os.getenv(env_name) if env_name else None) or settings.openrouter_api_key
            providers.append(
                OpenRouterProvider(
                    api_key=resolved_key,
                    vendor=m.get("vendor"),
                    timeout_seconds=float(m.get("timeout_seconds", settings.provider_timeout_seconds)),
                    **common,
                )
            )
        elif provider_name == "google":
            providers.append(GoogleGeminiProvider(api_key=settings.google_api_key, **common))
        elif provider_name == "groq":
            providers.append(GroqProvider(api_key=settings.groq_api_key or os.getenv("GROQ_API_KEY", ""), **common))
        else:
            raise ValueError(f"Unsupported provider: {provider_name}")
    return providers


def get_provider_catalog() -> list[dict]:
    # Safe metadata for leaderboard/UI (no secrets)
    return [
        {
            "key": m["key"],
            "display_name": m.get("display_name", m["key"]),
            "vendor": m.get("vendor"),
            "provider": m["provider"],
            "model_id": m["model_id"],
        }
        for m in settings.model_configs()
    ]
