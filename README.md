# sre-diagnosis-agent

An open-source learning project: a conversational **SRE diagnosis agent** (runbook lookup and read-only incident triage) built on public data (Kubernetes docs, public postmortems). The goal is to practice and document the full production stack of an AI agent: RAG, tool calling, orchestration, evaluation, guardrails and observability.

> Status: **planning**. No implementation yet. See [docs/study-plan.md](docs/study-plan.md) for the roadmap; check the commit history for real progress.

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

## Docs

- [docs/tech-stack.md](docs/tech-stack.md): the common skill stack for AI agent engineer roles, and how this project covers it.
- [docs/study-plan.md](docs/study-plan.md): the 12-week plan with acceptance criteria.

## License

MIT
