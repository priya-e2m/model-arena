# Model Arena — Architecture & Design

## Product architecture
- Frontend: React + TypeScript, built with Vite and Tailwind CSS.
- Data boundary: `src/mockApi.ts` implements the API contract locally with seeded sample data and async behavior. Replace this module to connect a real FastAPI backend.
- Routes/views: Arena (`/`), Leaderboard (`/leaderboard`), History (`/history`). Client-side navigation preserves a single-page experience.
- No managed server or database; all sample rounds are generated in the browser and stored for the current session.
- Presentation: answer bodies remain anonymous until the vote is confirmed. Revealed metadata and judge output are only exposed by the vote endpoint.

## Design
- Movement: quiet, editorial data-product interface inspired by compact developer tools.
- Principles: keep the prompt and answer comparison central; remove decorative chrome; disclose model identity only after voting; show dense analytics with clear hierarchy.
- Color: warm off-white and charcoal neutrals with a restrained indigo accent; semantic green/amber only for outcomes.
- Layout: narrow centered workspace with a persistent compact top bar; answer cards use three equal columns on wide screens and stack on smaller screens.
- Signature details: small arena-mark wordmark; hairline separators; tiny uppercase section labels.
- Interactions: keyboard-focusable navigation and choices, clear confirmation step for irreversible votes, direct error/retry and empty states.
- Motion: brief soft fade/slide for result reveal; reduced-motion preferences respected.
- Typography: system sans-serif stack with Inter when available; compact label hierarchy and readable body line-height.
- Brand essence: a private agency-team workbench for grounded, anonymous model comparisons; calm, precise, practical.
- Voice: concise and factual. Examples: “Run a blind comparison.” “Your vote reveals the models.”
- Mark: two offset rounded bars inside a thin square, hinting at comparison without implying a winner.
- Accent: indigo #5947E8, reserved for actions and current navigation.
