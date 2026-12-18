# Model Arena — Requirements

## Core
- Internal responsive tool to compare three anonymous AI answers by task category; answers remain blinded until the human confirms a vote.
- Categories: Ad copy, Summarization, Data extraction, Coding, Reasoning.
- React + TypeScript + Tailwind CSS; all mock API data and API-contract behavior live in `src/mockApi.ts` for a later FastAPI swap.
- Minimal, professional data-product UI; light/dark theme; visible focus and keyboard support.

## Arena
- Category tabs; prompt textarea capped at 4000 characters; category-filtered seeded-prompt menu; category-specific collapsible evaluation guidelines.
- Async run action with loading state; three answer cards with readable markdown/code and copy actions; errors/timeouts shown per answer and excluded from voting.
- Five possible voting outcomes: A, B, C, tie, none. Require a second confirmation action; judge and model details remain unavailable until vote is committed.
- Post-vote reveal includes model/provider/ID, latency, input/output token counts, actual/estimated cost, chosen answer highlight, judge pick/reasoning/model/status and agreement state; new-round action.
- Developer menu can simulate a provider timeout.

## Leaderboard
- Category/date filters; Human votes, LLM judge, and Human vs Judge tabs.
- Human/judge model statistics: rank, win rate with evaluation count and low-sample warning, latency, cost, success rate, compact chart.
- Comparison KPIs include agreement, compared rounds, disagreements, and human Tie/None count; grouped model win-rate chart, category agreement display, filterable Same/Different rounds table, detail drawer.
- Tie/None are outcomes and agree only when identical. Explain that human votes are ground truth.

## History
- Past-round list with prompt, category, date, human/judge pick, Same/Different; row opens full detail.

## Data/quality
- API contract functions for prompt lookup, round creation/vote reveal, leaderboard, comparison, and round history.
- Seed about 60 varied historical rounds across three models (Gemini, GPT-OSS, Qwen), with latency/cost/failure variation and approximately 70% human/judge agreement.
- Include async loading/error/empty feedback, responsive behavior, usable status contrast, visible focus, and route manifest.
