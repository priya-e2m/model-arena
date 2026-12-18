from __future__ import annotations

import httpx
from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["health"])

SUGGESTED_REPLACEMENTS: dict[str, str] = {
    "google": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "mistral": "mistral-small-latest",
}


async def _check_provider_model(provider: str, model_id: str) -> dict:
    p = provider.lower()

    if p == "openrouter":
        if not settings.openrouter_api_key:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": "OPENROUTER_API_KEY is missing",
                "suggested_replacement": None,
            }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    "https://openrouter.ai/api/v1/models",
                    headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
                )
            if r.status_code != 200:
                return {
                    "provider": p,
                    "model_id": model_id,
                    "reachable": False,
                    "error": f"OpenRouter API returned {r.status_code}",
                    "suggested_replacement": None,
                }
            models_data = r.json().get("data", [])
            ids = [m.get("id", "") for m in models_data]
            found = model_id in ids
            free_candidates = [i for i in ids if i.endswith(":free")]
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": found,
                "error": None if found else f"Model {model_id} not in OpenRouter models",
                "suggested_replacement": None if found else (free_candidates[0] if free_candidates else None),
            }
        except Exception as exc:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": str(exc),
                "suggested_replacement": None,
            }

    if p == "google":
        if not settings.google_api_key:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": "GOOGLE_API_KEY is missing",
                "suggested_replacement": SUGGESTED_REPLACEMENTS["google"],
            }
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={settings.google_api_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(url)
            if r.status_code != 200:
                return {
                    "provider": p,
                    "model_id": model_id,
                    "reachable": False,
                    "error": f"Google API returned {r.status_code}",
                    "suggested_replacement": SUGGESTED_REPLACEMENTS["google"],
                }
            names = [m.get("name", "") for m in r.json().get("models", [])]
            found = any(n.endswith(f"/{model_id}") or n == model_id for n in names)
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": found,
                "error": None if found else f"Model {model_id} not in Google list-models",
                "suggested_replacement": None if found else SUGGESTED_REPLACEMENTS["google"],
            }
        except Exception as exc:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": str(exc),
                "suggested_replacement": SUGGESTED_REPLACEMENTS["google"],
            }

    if p == "groq":
        if not settings.groq_api_key:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": "GROQ_API_KEY is missing",
                "suggested_replacement": SUGGESTED_REPLACEMENTS["groq"],
            }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    "https://api.groq.com/openai/v1/models",
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                )
            if r.status_code != 200:
                return {
                    "provider": p,
                    "model_id": model_id,
                    "reachable": False,
                    "error": f"Groq API returned {r.status_code}",
                    "suggested_replacement": SUGGESTED_REPLACEMENTS["groq"],
                }
            ids = [m.get("id", "") for m in r.json().get("data", [])]
            found = model_id in ids
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": found,
                "error": None if found else f"Model {model_id} not in Groq list-models",
                "suggested_replacement": None if found else SUGGESTED_REPLACEMENTS["groq"],
            }
        except Exception as exc:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": str(exc),
                "suggested_replacement": SUGGESTED_REPLACEMENTS["groq"],
            }

    if p == "mistral":
        if not settings.mistral_api_key:
            return {
                "provider": p,
                "model_id": model_id,
                "reachable": False,
                "error": "MISTRAL_API_KEY is missing",
                "suggested_replacement": SUGGESTED_REPLACEMENTS["mistral"],
            }
        return {"provider": p, "model_id": model_id, "reachable": True}

    return {"provider": p, "model_id": model_id, "reachable": False, "error": f"Unknown provider: {p}"}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/health/providers")
async def health_providers():
    results = []
    for m in settings.model_configs():
        results.append(await _check_provider_model(m["provider"], m["model_id"]))
    judge = await _check_provider_model(settings.judge_provider, settings.judge_model)
    all_ok = all(r.get("reachable") for r in results)
    return {"status": "ok" if all_ok else "degraded", "models": results, "judge": judge}
