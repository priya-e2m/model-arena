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


## Vote Choice Enum & LLM-as-a-Judge

- **Unified `votes.choice` enum (`A` | `B` | `C` | `tie` | `none`)**: Replaces `is_tie`/`is_negative` booleans while keeping a nullable `winning_response_id` and `UNIQUE(round_id, evaluator_id)`. `tie` and `none` rounds count toward `evaluated_rounds` (sample size) without awarding a win to any model, and are surfaced separately on the leaderboard.
- **Judge Model Selection (`JUDGE_PROVIDER`, `JUDGE_MODEL`)**: Defaults to `google` / `gemini-2.0-flash`, which is distinct from the three competitor models (`gemini-1.5-flash`, `llama-3.3-70b-versatile`, `qwen-qwq-32b`) to reduce **self-preference bias** (models favouring their own outputs).
- **Position-Bias Mitigation**: The judge receives anonymised responses with no model names, and their presentation order (`A`/`B`/`C`) is re-shuffled independently before calling the judge; the judge's pick is then mapped back to the underlying `response_id` and canonical `anonymous_label`.
- **Failure Isolation & Ground Truth**: The judge runs asynchronously *after* the human vote is committed, at `temperature=0` with a 30s timeout and 1 retry on invalid JSON. Judge failures are persisted with `status="failed"` and return `agreement="unavailable"` without blocking voting. **Human votes remain the ground truth** for model quality—LLM judges are useful for scalable directional signal and agreement tracking, not as a replacement for human preference.


## OpenRouter Free Models & Provider vs Vendor

- **OpenRouter (`openrouter`)**: Single API route (`https://openrouter.ai/api/v1/chat/completions`) serving all three arena competitors:
  - `nvidia/nemotron-3-ultra-550b-a55b:free` (Vendor: NVIDIA, 60s timeout)
  - `inclusionai/ling-3.2-flash:free` (Vendor: Ant Group / inclusionAI, 30s timeout)
  - `liquid/lfm-3-1.7b:free` (Vendor: Liquid AI, 30s timeout)
- **Provider vs Vendor**: `provider` records the API route (`openrouter`), while `vendor` records the model maker (`NVIDIA`, `Ant Group (inclusionAI)`, `Liquid AI`).
- **Free-Tier Caveats**: Actual cost is `$0`; reasoning (`<think>` blocks / `reasoning` field) is stripped before display, and reasoning tokens are added to `output_tokens` when reported.

## JWT Authentication & Per-User Data

- **Short-lived JWT access token + rotating httpOnly refresh cookie**: Access tokens (HS256, 20m default) are kept in memory on the frontend (`AuthContext`) rather than `localStorage` to mitigate XSS token theft. Refresh tokens are stored hashed (SHA-256) in `refresh_tokens` and delivered via `httpOnly`, `SameSite=Lax` (`Secure` when `COOKIE_SECURE=true`) cookies, rotating on every `/api/auth/refresh` call.
- **Feature-flagged rollout (`AUTH_ENABLED` / `VITE_AUTH_ENABLED`, default `false`)**: Keeps `main` behavior 100% intact for anonymous evaluators, CI, and existing demos while allowing opt-in per-user authentication.
- **Additive, reversible Alembic migration (`0006_jwt_auth`)**: Creates `users` and `refresh_tokens` and adds nullable `user_id` foreign keys to `rounds` and `votes` so existing anonymous rows remain valid and `downgrade()` cleanly reverses the schema.

## Typography & Spacing Scale

- **Instrument Sans + IBM Plex Mono**: Replaced `Fraunces` and `DM Sans` with `Instrument Sans` (400/500/600) for UI, headings, KPI numbers, and ballot labels, paired with `IBM Plex Mono` (400/500) and `tabular-nums` for model IDs, latency, tokens, cost, and win rates.
- **17px base / 13px minimum type scale**: Set `html { font-size: 100%; }` and `body` to `1.0625rem` (`17px`) with `1.55` line-height, and enforced `--text-xs: 0.8125rem` (`13px`) as the floor across all UI elements, alongside `44px` minimum click targets and `56px–64px` table rows.
## App-Level Rate Limiting & Login Gate

- **App-level vs. Provider-level rate limits**: `app_rate_limit` protects Model Arena endpoints from abuse (brute-force login/register, excessive round runs/votes) and surfaces `X-RateLimit-*` + `Retry-After` headers to the UI. It is completely separate from `provider_rate_limit` (OpenRouter/Gemini backoff and circuit breakers).
- **Fail-open Redis / In-memory store**: Defaults to an in-memory sliding window for single-instance deployments; `REDIS_URL` enables shared multi-instance counters and fails open with a logged warning if unreachable so Redis outages never take down the app.
- **Login gate & `next` validation**: When `AUTH_ENABLED=true`, `/` shows a dedicated login gate instead of the prompt form, and `sanitizeNextPath` restricts post-login redirects to same-site relative paths.
