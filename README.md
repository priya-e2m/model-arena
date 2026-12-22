# Model Arena for the Team (MVP)

Internal tool to compare 3 AI model answers side-by-side on real team tasks, vote blind, reveal model identities/metrics, and track a leaderboard by task type.

This MVP is **dummy-data ready**: by default it runs with deterministic mock providers (no API keys required) so the full flow works locally. Real Google/Groq providers are included and can be enabled via env config.

## Live Deployment (Railway)
- **Frontend**: https://frontend-production-c2d015d8.up.railway.app
- **Backend Health**: https://model-arena-production.up.railway.app/api/health
- **API Docs**: https://model-arena-production.up.railway.app/docs

## Stack
- Frontend: React + TypeScript + Tailwind CSS (Vite)
- Backend: FastAPI (async) + Pydantic + SQLAlchemy + Alembic + Pytest
- DB: PostgreSQL
- Providers: Google AI Studio (Gemini) + Groq (configurable), behind a common `LLMProvider` interface
- Docker Compose for local run (frontend + backend + postgres + migrations + seed)

## Quick start (Docker)
1. Copy env file:
   ```bash
   cp .env.example .env
   ```
2. Start everything:
   ```bash
   docker compose up --build
   ```
3. Open:
   - Frontend: http://localhost:5173
   - Backend API: http://localhost:8000/api/health
   - API docs: http://localhost:8000/docs

`docker compose up` runs Postgres, applies Alembic migrations, seeds 20 prompts, then starts backend and frontend.

## Default demo mode (no keys needed)
`.env.example` defaults to `USE_DUMMY_PROVIDERS=true`.
- 3 configured mock models (2 providers: `google`, `groq`) run in parallel.
- Responses are synthetic but the full product flow is real (persisted rounds/votes, blind reveal, leaderboard).
- You can simulate a timeout with `FORCE_TIMEOUT_MODEL_KEY=groq-qwen-mock` (or any configured model key).

## Using real providers
Set in `.env`:
```env
USE_DUMMY_PROVIDERS=false
GOOGLE_API_KEY=...
GROQ_API_KEY=...
```
Then confirm/adjust model IDs in env (`MODEL_*` vars). The backend uses the same provider interface and runner; adding a model is config-only.

## Project structure
- `backend/` FastAPI app, providers, Alembic migrations, seed data, tests
- `frontend/` React/Vite app (Arena + Leaderboard)
- `docker-compose.yml` local orchestration
- `.github/workflows/ci.yml` CI (backend tests/lint, frontend build/typecheck)

## Core flow
1. Pick task category + seeded/custom prompt.
2. Backend runs same prompt on 3 configured models in parallel (`asyncio.gather`) with per-provider timeout.
3. UI shows anonymized Answer A/B/C (randomized order). Pre-vote API response contains no model identity/metrics.
4. User votes blind (one vote per evaluator per round, enforced server-side + DB unique constraint).
5. Reveal shows model name, exact model ID, latency, token usage, actual cost, and estimated paid cost.
6. Leaderboard aggregates by task type / overall.

## API
- `GET /api/health`
- `GET /api/prompts?category=`
- `POST /api/rounds` (runs models, returns anonymized responses only)
- `POST /api/rounds/{round_id}/vote` (records vote, returns reveal + metrics)
- `GET /api/rounds` (history)
- `GET /api/rounds/{round_id}` (round detail; reveal fields only after vote)
- `GET /api/leaderboard?category=`

## Tests
Backend tests mock providers (no API keys required).

Run locally:
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

Frontend:
```bash
cd frontend
npm install
npm run typecheck
npm run build
```

## Demo script (manual)
1. **Run + vote:** Arena -> select `Ad Copy` -> pick "Dental clinic Google Ads headline" -> Run Arena -> vote for A/B/C.
2. **Reveal:** confirm model names/IDs, latency, tokens, actual/estimated cost appear after vote.
3. **Leaderboard:** open Leaderboard -> filter by `Ad Copy` -> verify win rate + sample size updated.
4. **Timeout handling:** set `FORCE_TIMEOUT_MODEL_KEY=groq-llama-mock` in `.env`, restart backend, run a round -> one answer shows timeout/error but others render and round is votable; if all fail, UI shows error + retry.

## Deployment notes
### Frontend (Railway or Vercel)
- **Railway**:
  - Root directory: `frontend` (uses `frontend/Dockerfile` + Nginx on port `80`).
  - Set **Target Port** to `80` under **Settings → Networking**.
  - Set `VITE_API_BASE_URL=https://<your-backend>.up.railway.app/api` **before** building (must include `https://` and `/api`).
- **Vercel**:
  - Project root: `frontend/`
  - Build command: `npm run build`, Output: `dist`
  - Env: `VITE_API_BASE_URL=https://<your-backend>/api`
  - `frontend/vercel.json` includes SPA rewrite.

### Backend + DB (Railway)
- Root directory: `backend` (uses `backend/Dockerfile` and `backend/railway.json`, Target Port `8000`).
- Provision Railway PostgreSQL and set `DATABASE_URL=${{Postgres.DATABASE_URL}}`.
- Set `ALLOWED_ORIGINS=https://<your-frontend-domain>` (must include `https://`, no trailing slash).
- Set `USE_DUMMY_PROVIDERS=true` for mock mode, or `false` with `GOOGLE_API_KEY` / `OPENROUTER_API_KEY` and `MODELS_JSON`.
- Start command runs `alembic upgrade head`, `python -m app.seed.seed`, and `uvicorn`.

## Environment variables
See `.env.example` for full list (API keys, DB URL, model config, timeout, CORS, access key placeholder, dummy/timeout simulation flags).


## LLM-as-a-Judge & Comparison Endpoints

- **Extra Vote Choices**: `POST /api/rounds/{id}/vote` accepts `choice` (`"A"`, `"B"`, `"C"`, `"tie"`, or `"none"`) and returns the reveal, `judge_verdict`, and `agreement` (`"same"`, `"different"`, or `"unavailable"`).
- **Judge Configuration**: Set `JUDGE_PROVIDER` (default `google`) and `JUDGE_MODEL` (default `gemini-2.0-flash`) in `.env`. When `USE_DUMMY_PROVIDERS=true`, a deterministic mock judge is used.
- **Leaderboard & Comparison**:
  - `GET /api/leaderboard` includes human & judge win rates, sample sizes, `tie_rounds`, and `negative_rounds`.
  - `GET /api/leaderboard/comparison?category=` returns overall and per-category human–judge agreement rates, per-model human vs. judge win rates, and round-by-round picks.


## OpenRouter Configuration

Set `OPENROUTER_API_KEY` in `.env` (see `.env.example`). `GET /api/health/providers` checks each configured model ID against `GET https://openrouter.ai/api/v1/models` and suggests a `:free` replacement if a model is unavailable.

## Authentication (Optional, Feature-Flagged)

Authentication is disabled by default (`AUTH_ENABLED=false`, `VITE_AUTH_ENABLED=false`) so the anonymous evaluator flow works out of the box.

To enable JWT authentication:
1. Set backend env vars in `.env`:
   - `AUTH_ENABLED=true`
   - `JWT_SECRET=<random-string-at-least-32-chars>` (startup fails if missing or shorter than 32 chars)
   - `ACCESS_TOKEN_MINUTES=20`
   - `REFRESH_TOKEN_DAYS=14`
   - `COOKIE_SECURE=false` (`true` in production HTTPS)
   - `ALLOWED_ORIGINS=http://localhost:5173`
2. Set frontend env var in `frontend/.env` (or build env):
   - `VITE_AUTH_ENABLED=true`
3. Run migrations:
   ```bash
   cd backend
   alembic upgrade head
   ```
4. Create the first admin user (no default credentials exist):
   ```bash
   cd backend
   python -m app.cli create-user --email admin@example.com --password "your-secure-password" --display-name "Admin" --admin
   ```

## App-Level Rate Limiting & Login Gate (Optional, Feature-Flagged)

- `RATE_LIMIT_ENABLED` (default `false`): enables sliding-window app-level rate limiting (`login`: 5/min per IP & email, `register`: 3/hr per IP, `run`: 10/min per user, `vote`: 30/min per user, `global`: 120/min per IP) and account lockout (`LOCKOUT_ATTEMPTS=5`, `LOCKOUT_MINUTES=15`).
- `REDIS_URL` (optional): use Redis for multi-instance rate limiting; if unset, an in-memory per-process store is used. Fails open with a warning if Redis is unreachable.
- `TRUSTED_PROXY_COUNT` (default `0`): number of trusted reverse proxies before reading `X-Forwarded-For`.
- `PUBLIC_LEADERBOARD` (default `true`): set to `false` to require login for `/api/leaderboard*` when `AUTH_ENABLED=true`.
- `MAX_REQUEST_BYTES` (default `1048576`) & `MAX_PROMPT_CHARS` (default `4000`): request/prompt size limits.

## Cost Simulator (Optional, Feature-Flagged)

- `COST_SIMULATOR_ENABLED` (default `false`): enables `GET /api/insights/cost-simulator` on the backend.
- `VITE_COST_SIMULATOR_ENABLED` (default `false`): enables the **Cost** tab on the Leaderboard page.
