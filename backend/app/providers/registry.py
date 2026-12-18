from __future__ import annotations

from app.config import settings
from app.providers.base import LLMProvider
from app.providers.dummy import DummyProvider
from app.providers.real_providers import GoogleGeminiProvider, GroqProvider


def get_configured_providers() -> list[LLMProvider]:
    providers: list[LLMProvider] = []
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
        if settings.use_dummy_providers or key.endswith("-mock"):
            providers.append(
                DummyProvider(
                    provider=provider_name,
                    force_timeout=(force_timeout == key),
                    force_error=(force_error == key),
                    **common,
                )
            )
        elif provider_name == "google":
            providers.append(GoogleGeminiProvider(api_key=settings.google_api_key, **common))
        elif provider_name == "groq":
            providers.append(GroqProvider(api_key=settings.groq_api_key, **common))
        else:
            raise ValueError(f"Unsupported provider: {provider_name}")
    return providers


def get_provider_catalog() -> list[dict]:
    # Safe metadata for leaderboard/UI (no secrets)
    return [
        {
            "key": m["key"],
            "display_name": m.get("display_name", m["key"]),
            "provider": m["provider"],
            "model_id": m["model_id"],
        }
        for m in settings.model_configs()
    ]
