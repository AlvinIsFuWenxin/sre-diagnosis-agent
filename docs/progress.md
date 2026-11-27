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

Phase 0, week 1 of 12: **done**. Week 2: the key-free part is done; the live-API part waits for a human-created API key.

| Item | State | Evidence |
|---|---|---|
| Repo and license | done | MIT, public on GitHub |
| API skeleton (FastAPI, Postgres pool, Redis cache, idempotency keys) | done | `src/sre_agent/` |
| Tests | done | 32 passed with `SRE_AGENT_INTEGRATION=1` (31 plus 1 skipped without it); `ruff check` clean |
| LLM layer (`src/sre_agent/llm/`) | done, fake only | `LLMClient` Protocol, `FakeLLM`, per-call usage log, schema-validated output with one retry; `tests/test_llm.py`, `tests/test_structured.py`. No real Anthropic adapter yet |
| Tools and tool loop | done, mocked data | `tools/`: 2 tools with pydantic validation (`query_metrics`, `lookup_docs`); `tool_loop.py`: invalid args go back to the model as an error result and it retries, max-steps guard; `tests/test_tools.py`, `tests/test_tool_loop.py` |
| CI | done | GitHub Actions run on `ca175c8` succeeded (ruff + pytest with service containers) |
| Local services | working | `docker compose up -d` gives pgvector/pg16 and Redis, loopback only |
| Local embedding smoke test | done | `nomic-embed-text` via Ollama, 768 dims; 3 of 3 toy queries ranked correctly. Not an evaluation |
| Anthropic API key | **not created** | Needed for week 2 |
| `kind` / `kubectl` | not installed | Needed from week 6 |
| RAG, agent loop, eval, guardrails, tracing, MCP | not started | |

## Next steps (week 2: LLM API basics)

Acceptance: a script that calls 2 tools and retries when the output fails schema validation. Verified so far only against `FakeLLM` (the retry behaviour is tested; no real model has been called).

1. Human: create a separate Anthropic API key for this project and set a monthly spend limit before the first call. Put it in `.env`; never paste it into a chat or commit it.
2. Human: approve adding the `anthropic` dependency (new third-party package, not yet installed).
3. Real adapter implementing `LLMClient` on the `anthropic` SDK. Parameters come from the `claude-api` skill, not memory; note it advises a forced `tool_choice` is rejected on newer models, so steer with `auto`.
4. One opt-in live test behind an env flag; then record tokens per request here (cost baseline from [resources.md](resources.md)).

## Architecture decision (proposed, not yet implemented)

Target layering and request path are in [architecture.md](architecture.md). Key rules: packages are created in the week they are needed; every external dependency gets a Protocol plus an in-memory fake; week 6 and week 7 agents implement one `AgentRunner` interface; guardrails wrap the agent. Nothing under `src/` has been restructured yet.

## Open decisions

- Embeddings: local `nomic-embed-text` first; compare with a hosted model in the week 5 retrieval eval. Chinese-language support is undecided and untested.
- Whether to add a Langfuse cloud account (week 10) or self-host.
- Which public postmortems and docs to ingest, after checking each license (week 3).

## Known issues

- `ruff format --check` flags the week 1 files `src/sre_agent/repository.py` and `tests/test_integration.py`; CI only runs `ruff check`, so left as is.
- `run_tool_loop` ignores `stop_reason` (a truncated `max_tokens` reply would be returned as a final answer); handle in the week 6 agent loop.
- `fastapi.testclient` prints a deprecation warning about `httpx` vs `httpx2`; harmless for now, revisit when upgrading dependencies.
- Embedding model name and dimension must live in config; changing models means re-embedding and resizing the pgvector column.

## Session log

| Date | What happened |
|---|---|
| 2026-11-27 | Created the repo, plan, tech stack and resource checklist; enabled secret scanning; chose local embeddings and smoke-tested them; built the week 1 API skeleton with tests and CI (green). |
| 2026-11-27 | Wrote the target architecture ([architecture.md](architecture.md)). Built the key-free part of week 2 test-first: `llm/` (Protocol, fake, usage log, structured output with retry), `tools/`, `tool_loop.py`; 32 tests pass locally. Real API calls blocked on a human-created key. |

## How to update

At the end of each session: change the status table and "Next steps", add one line to the session log, move resolved items out of "Open decisions" and "Known issues", and commit `docs/progress.md` together with the code it describes. Only record things you verified (test output, CI result, a measured number).
