# Progress and handoff log

Read this first in every session. Update it before ending a session (see "How to update" at the bottom).

## Goal

Build `sre-diagnosis-agent`, a public learning project: a conversational SRE diagnosis agent (runbook lookup and read-only incident triage) on public data. It must demonstrate the common AI-agent-engineer stack: RAG, tool calling, orchestration, evaluation, guardrails, observability. Full plan: [study-plan.md](study-plan.md). Stack rationale: [tech-stack.md](tech-stack.md). Resources: [resources.md](resources.md).

## Rules for every session

- Public data only. No employer, customer or production data, not even redacted.
- Tools are read-only and target only a local `kind` cluster; always pass an explicit `--context`.
- No secrets in the repo. Keys go in `.env` (ignored) or CI secrets; `.env.example` has names only. Secret scanning and push protection are enabled on GitHub.
- The README must describe only what exists. Update its status line when progress changes.
- Do not claim a feature is done without a passing test or a measured number.
- Commit style: `type(scope): subject`, English, at most 50 characters, imperative. Ask before pushing.

## Current status (last updated 2026-11-27)

Phase 0, week 1 of 12: **done**. Week 2 has not started.

| Item | State | Evidence |
|---|---|---|
| Repo and license | done | MIT, public on GitHub |
| API skeleton (FastAPI, Postgres pool, Redis cache, idempotency keys) | done | `src/sre_agent/` |
| Tests | done | 11 unit tests with in-memory fakes, 1 integration test against real Postgres and Redis; all 12 passed locally |
| CI | done | GitHub Actions run on `ca175c8` succeeded (ruff + pytest with service containers) |
| Local services | working | `docker compose up -d` gives pgvector/pg16 and Redis, loopback only |
| Local embedding smoke test | done | `nomic-embed-text` via Ollama, 768 dims; 3 of 3 toy queries ranked correctly. Not an evaluation |
| Anthropic API key | **not created** | Needed for week 2 |
| `kind` / `kubectl` | not installed | Needed from week 6 |
| RAG, agent loop, eval, guardrails, tracing, MCP | not started | |

## Next steps (week 2: LLM API basics)

Acceptance: a script that calls 2 tools and retries when the output fails schema validation.

1. Human: create a separate Anthropic API key for this project and set a monthly spend limit before the first call. Put it in `.env`; never paste it into a chat or commit it.
2. Check current model IDs, tool-use and structured-output parameters in the official docs (or the `claude-api` skill); do not write parameters from memory.
3. Add an `llm` module: one thin client wrapper, usage logging (input/output tokens) per call.
4. Implement 2 simple tools (for example a mocked metrics query and a docs lookup) with pydantic argument validation.
5. Add schema-validated output with one retry that feeds the validation error back to the model.
6. Tests with a fake client (no network in CI); one opt-in live test behind an env flag.
7. Record tokens per request in this file, to start the cost baseline from [resources.md](resources.md).

## Architecture decision (proposed, not yet implemented)

Target layering and request path are in [architecture.md](architecture.md). Key rules: packages are created in the week they are needed; every external dependency gets a Protocol plus an in-memory fake; week 6 and week 7 agents implement one `AgentRunner` interface; guardrails wrap the agent. Nothing under `src/` has been restructured yet.

## Open decisions

- Embeddings: local `nomic-embed-text` first; compare with a hosted model in the week 5 retrieval eval. Chinese-language support is undecided and untested.
- Whether to add a Langfuse cloud account (week 10) or self-host.
- Which public postmortems and docs to ingest, after checking each license (week 3).

## Known issues

- `fastapi.testclient` prints a deprecation warning about `httpx` vs `httpx2`; harmless for now, revisit when upgrading dependencies.
- Embedding model name and dimension must live in config; changing models means re-embedding and resizing the pgvector column.

## Session log

| Date | What happened |
|---|---|
| 2026-11-27 | Created the repo, plan, tech stack and resource checklist; enabled secret scanning; chose local embeddings and smoke-tested them; built the week 1 API skeleton with tests and CI (green). |

## How to update

At the end of each session: change the status table and "Next steps", add one line to the session log, move resolved items out of "Open decisions" and "Known issues", and commit `docs/progress.md` together with the code it describes. Only record things you verified (test output, CI result, a measured number).
