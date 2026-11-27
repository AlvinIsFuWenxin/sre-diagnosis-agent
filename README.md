# sre-diagnosis-agent

An open-source learning project: a conversational **SRE diagnosis agent** (runbook lookup and read-only incident triage) built on public data (Kubernetes docs, public postmortems). The goal is to practice and document the full production stack of an AI agent: RAG, tool calling, orchestration, evaluation, guardrails and observability.

> Status: **week 2 of 12, partly done**. Exists: a FastAPI incident-notes API (Postgres, Redis caching, idempotency keys), an LLM client interface with a fake for tests, two mocked tools with schema validation, and a tool loop that feeds validation errors back to the model. No real model has been called yet. There is no RAG, real agent or evaluation code yet. See [docs/study-plan.md](docs/study-plan.md) for the roadmap; the commit history shows real progress.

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
