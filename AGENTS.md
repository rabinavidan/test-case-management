# AGENTS.md — working in this repo

Instructions for any AI coding agent (Claude Code, Copilot, Cursor, …) and
for humans. Short on purpose: it is loaded into every agent session, so each
line has to earn its place. `tests/tooling/test_agents_md.py` fails if a path
below stops existing.

## What this is

TestFlow — a test-case management app. FastAPI backend, a vanilla-JS SPA,
the same domain also split into microservices, and the test automation
around all of it.

| Area | Where | Notes |
|---|---|---|
| Monolith API | `api/` | `api/main.py` wires the app; one router per resource in `api/routers/` |
| Microservices | `services/` | Same API contract as the monolith — `services/README.md` |
| Shared models | `shared/` | Request/response schemas both stacks use |
| Frontend | `static/` | `app.js` is the product SPA; `portfolio.js` is the guest-home portfolio |
| Tests | `tests/` | One folder per layer — `tests/README.md` is the map |
| LLM evals | `evals/` | Quality measurement for the AI features, not pass/fail tests |
| Local k8s | `k8s/`, `lab/` | kind cluster; nothing here is applied by CI |

## Commands

```bash
pytest tests/backend tests/tooling          # all Python layers (CI runs these with --cov, floor 85%)
pytest tests/infra                          # needs kubectl
ruff check .
cd tests/e2e && npm run lint && npm run typecheck
cd tests/e2e && npm test                    # Playwright, needs the API on :8000
uvicorn api.main:app --port 8000            # run the monolith
```

## Rules that CI enforces — don't work around them

- **E2E layering** (`tests/e2e/eslint.config.mjs`): specs contain scenarios
  and assertions only — no selectors, URLs, raw HTTP, `networkidle` or
  sleeps. Those belong in `pages/`, `api/`, `flows/`. Only `config/` reads
  `process.env`.
- **Assertion Guard** (`scripts/assertion_guard.py`): never delete, skip,
  loosen or invert an `expect()` to make a test pass. Fix the selector or the
  product; a real assertion change needs a human-approved reason.
- **Monolith/services parity**
  (`tests/backend/contract/test_monolith_services_parity.py`): a route both
  stacks expose must change on both sides.
- **Coverage**: new code gets a test at the layer it changes (`tests/README.md`,
  "Where does a new test go?").
- **Prompts**: a change to `api/ai_prompts.py` changes the prompt's version;
  `eval-harness.yml` gates it against `evals/baselines/`.

## Harness

`.claude/settings.json` runs `.claude/hooks/check-edited-file.sh` after every
Write/Edit: ruff on a `.py` file, ESLint on a `tests/e2e` file. A failure is
fed back to the agent immediately, so lint and layering errors are fixed at
the edit, not discovered in CI.

## Never

- Commit a secret, token or real credential. Placeholders stay placeholders.
- Add a workflow, script or dependency that sends repository data or
  secrets to an external host. (A workflow doing exactly that was found and
  removed from this repo — see PR #327.)
- Rewrite history on `main` or force-push a shared branch.
