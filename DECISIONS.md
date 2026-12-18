# DECISIONS

## 1. Models chosen (defaults)
- **Google:** `gemini-1.5-flash` (config key `google-gemini-flash`) — fast/cheap default for real-provider mode.
- **Groq:** `llama-3.3-70b-versatile` (config key `groq-llama`) — strong general model.
- **Groq:** `qwen-qwq-32b` (config key `groq-qwen`) — reasoning-oriented second Groq model.
All are config-driven via env (`MODELS_JSON`/model env vars in implementation). For the requested “dummy data for now” mode, defaults point to deterministic mock providers (`USE_DUMMY_PROVIDERS=true`) so the app runs without keys.

## 2. Why async parallel execution
The core value is side-by-side comparison. Sequential calls would add latencies and bias perception. The backend uses `asyncio.gather(..., return_exceptions=True)` to start all provider calls concurrently and collect per-model outcomes independently.

## 3. Why 30s timeout
30s balances real-world LLM latency spikes with a responsive UX for an internal tool. Timeout is per provider call and configurable via `PROVIDER_TIMEOUT_SECONDS`. A timeout becomes a structured per-response failure (`status=timeout`) instead of failing the round.

## 4. Why single-winner blind voting
Single-winner voting keeps the MVP decision simple and produces an unambiguous win-rate metric. The UI hides identities/metrics before vote and reveals only after vote is recorded. (Tie option is a should-have; schema/API can support it without breaking MVP.)

## 5. Why win rate with sample size
Win rate is easy to explain but noisy with small samples. The leaderboard always shows evaluated round count next to win rate. Main leaderboard uses only complete 3-model voted rounds to avoid penalizing/benefiting models on broken rounds.

## 6. How partial failures are handled
- Runner captures provider exceptions/timeouts and stores failed responses with `status` + safe error.
- Round still returns successful answers.
- Frontend renders failure cards/messages per answer slot.
- If all providers fail, API returns a meaningful error and UI offers Retry.
- Failures are tracked and excluded from quality win-rate comparisons.

## 7. Cost tracking (actual vs estimated)
We use provider-reported token counts when available. Cost formula: `(input_tokens * price_in_per_mtok + output_tokens * price_out_per_mtok) / 1_000,000`. Free-tier actual spend is tracked as `$0` (`actual_cost`), while `estimated_cost` is always computed from configured prices for fair comparison.

## 8. Basic security choices
- API keys only in backend env vars; never sent to frontend.
- No model identity/metrics in pre-vote API responses.
- CORS restricted to configured frontend origin(s).
- `.env.example` provided; no secrets committed.
- Basic access key / rate-limit hooks included as should-have-ready config.

## 9. Features postponed
Elo ratings, streaming, AI-as-judge, multi-turn chat, fine-tuning, RAG, MCP, PDF/Excel export, complex roles, and full auth/SSO.
