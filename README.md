# sre-diagnosis-agent

An open-source learning project: a conversational **SRE diagnosis agent** (runbook lookup and read-only incident triage) built on public data (Kubernetes docs, public postmortems). The goal is to practice and document the full production stack of an AI agent: RAG, tool calling, orchestration, evaluation, guardrails and observability.

> Status: **early, no real model call yet**. Exists: a FastAPI incident-notes API (Postgres, Redis caching, idempotency keys), and, built test-first against fakes and in-memory backends, an LLM client interface, tools with schema validation, a budgeted agent loop with conversation memory and a `POST /v1/ask` endpoint (no agent is wired in by default, so it returns 503), hybrid retrieval (BM25 + vectors + RRF, with a pgvector store and a local Ollama embedder tested against the real services), retrieval metrics, regex guardrails and an in-memory tracer. Not done: a real Anthropic adapter, a real corpus and ingestion, LangGraph, MCP, Langfuse, and any measured retrieval or agent numbers. See [docs/progress.md](docs/progress.md) for the evidence per item.

## Scope

- Hybrid retrieval (keyword + vector + RRF, optional rerank) over public runbooks and postmortems, answers with citations.
- Agent loop with tool calling, step/token budgets and error recovery; later re-implemented with LangGraph for comparison.
- Multi-turn memory, clarifying questions, and refusal when evidence is missing.
- Evaluation: a golden set, regression runs, retrieval hit rate, faithfulness, tool-selection accuracy, latency and cost.
- Guardrails: prompt-injection regression set, PII redaction, human approval for any write action.
- Observability: per-run traces and a cost/latency dashboard.
- An MCP server exposing document search.

## Safety boundaries

- Public data only. No proprietary or employer data.
- Tools are read-only and run against a local `kind` cluster; nothing connects to production systems.
- No secrets in the repo (`.env` is ignored).

## Planned stack

Python 3.12, FastAPI, Postgres + pgvector, Redis, Claude API, LangGraph, Langfuse, Ragas/DeepEval, MCP.

## Quick start

```bash
uv sync
docker compose up -d                    # Postgres (pgvector) + Redis, loopback only
uv run pytest                           # unit tests with in-memory fakes
SRE_AGENT_INTEGRATION=1 uv run pytest   # also runs tests against real Postgres/Redis
uv run uvicorn sre_agent.main:app       # API on http://127.0.0.1:8000/docs
```

## Docs

- [docs/tech-stack.md](docs/tech-stack.md): the common skill stack for AI agent engineer roles, and how this project covers it.
- [docs/architecture.md](docs/architecture.md): target architecture and request path (only the API, Redis and Postgres exist so far).
- [docs/study-plan.md](docs/study-plan.md): the 12-week plan with acceptance criteria.
- [docs/resources.md](docs/resources.md): accounts, local environment, data sources and budget checklist.

## License

MIT
