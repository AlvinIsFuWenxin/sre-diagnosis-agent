# sre-diagnosis-agent

An open-source learning project: a conversational **SRE diagnosis agent** (runbook lookup and read-only incident triage) built on public data (Kubernetes docs, public postmortems). The goal is to practice and document the full production stack of an AI agent: RAG, tool calling, orchestration, evaluation, guardrails and observability.

> Status: **early, runs end to end on local components**. Exists: a FastAPI incident-notes API (Postgres, Redis caching, idempotency keys); an agent with tool calling, step and token budgets, a `POST /v1/ask` endpoint with optional per-session conversation memory in Redis (a session is remembered only when the request carries a `session_id`); hybrid retrieval (BM25 + vectors + RRF) on pgvector with local Ollama embeddings; retrieval and agent evaluation harnesses; regex guardrails; an in-memory tracer. The agent has been run against a local Ollama chat model (no paid API) and measured on a tiny, author-written sample (see [docs/progress.md](docs/progress.md)), so there are no benchmark claims. Three real corpora are ingested (Kubernetes debug docs in English and Chinese, CC BY 4.0, and the Prometheus docs, Apache-2.0); their golden sets are drafts awaiting human review, so there are no benchmark claims. Also built: a LangGraph version of the agent (optional, `SRE_AGENT_AGENT_IMPL=graph`, same results as the loop on the 17-question golden set), a read-only MCP server, a Langfuse tracer with a self-hosted local Langfuse (`scripts/langfuse_up.sh`, checked end to end with one real request) and a text Feynman tutor. Read-only Kubernetes tools (get pods, describe, logs) run against a local kind cluster with its own kubeconfig (`scripts/kind_up.sh`). A chat page is served at `/` (text, spoken answers, optional browser voice input). Exchanges can be recorded locally and reviewed by a side agent (`docs/local-verification.md`). Every answer is tagged with its source (docs, tools, or the model's own unverified knowledge). How to run and check everything locally, including the Langfuse login: [docs/local-verification.md](docs/local-verification.md). Not done: a hosted-model adapter. `/v1/ask` returns 503 unless `SRE_AGENT_AGENT_TABLE` names an ingested table; topics (`topics/*.toml`) and an optional push-to-talk voice loop exist, with the voice path checked on generated speech only.

## Scope (target)

- Hybrid retrieval (keyword + vector + RRF, optional rerank) over public runbooks and postmortems, answers with citations.
- Agent loop with tool calling, step/token budgets and error recovery; also implemented with LangGraph and compared on the golden set.
- Multi-turn memory, clarifying questions, and refusal when evidence is missing.
- Evaluation: a golden set, regression runs, retrieval hit rate, faithfulness, tool-selection accuracy, latency and cost.
- Guardrails: prompt-injection regression set, PII redaction, human approval for any write action.
- Observability: per-run traces and a cost/latency dashboard.
- An MCP server exposing document search.

## Safety boundaries

- Public data only. No proprietary or employer data.
- Tools are read-only and run against a local `kind` cluster; nothing connects to production systems.
- No secrets in the repo (`.env` is ignored).

## Stack

In use: Python 3.12, FastAPI, Postgres + pgvector, Redis, Ollama (local chat and embedding models). Optional groups: LangGraph, Langfuse, MCP, speech. Planned: Ragas/DeepEval. A hosted Claude model is optional, for comparison only.

## Quick start

```bash
uv sync
docker compose up -d                    # Postgres (pgvector) + Redis, loopback only; put SRE_AGENT_PG_PORT / SRE_AGENT_REDIS_PORT in .env if 5432 or 6379 is taken
./scripts/smoke_local.sh                # start everything and check it (compose, Ollama models, API, a real question)
uv run pytest                           # unit tests with in-memory fakes
SRE_AGENT_INTEGRATION=1 uv run pytest   # also runs tests against real Postgres/Redis
SRE_AGENT_INTEGRATION=1 SRE_AGENT_OLLAMA=1 uv run pytest   # plus live tests on a local Ollama model
uv run python -m sre_agent.local_eval   # measure retrieval and the agent on examples/ (needs Ollama and Postgres)
uv run python -m sre_agent.ingest_cli <dir>   # embed .md/.txt files into pgvector
./scripts/fetch_k8s_corpus.sh                 # fetch the pinned Kubernetes docs subset (also ./scripts/fetch_prometheus_corpus.sh)
uv sync --extra voice && uv run --extra voice python -m sre_agent.voice_cli   # talk to the agent (push to talk; start the API first)
uv run --extra mcp python -m sre_agent.mcp_server   # MCP server (stdio) exposing the document search
uv run python -m sre_agent.tutor_cli --learner you   # practise a concept with the Feynman tutor (start the API first)
uv run python -m sre_agent.eval_cli --table T --golden examples/<file>.jsonl   # compare retrieval modes on an ingested table (docs/corpus.md has the full recipe)
uv run uvicorn sre_agent.main:app       # API on http://127.0.0.1:8000/docs
SRE_AGENT_AGENT_TABLE=chunks_sre_docs uv run uvicorn sre_agent.main:app   # also builds the agent, so POST /v1/ask answers (needs Ollama and an ingested table, see docs/corpus.md)
```

## Docs

- [docs/tech-stack.md](docs/tech-stack.md): the common skill stack for AI agent engineer roles, and how this project covers it.
- [docs/architecture.md](docs/architecture.md): layers, component relationships and the request path, with what is built versus planned.
- [docs/progress.md](docs/progress.md): current status with evidence, local measurements, next steps.
- [docs/learning-agent.md](docs/learning-agent.md): the voice loop and topic configuration (built) and the Feynman tutor, mock interviews and AI infrastructure pack (not built).
- [docs/corpus.md](docs/corpus.md): the ingested corpus (source, pinned commit, license, attribution) and how to rebuild it.
- [docs/study-plan.md](docs/study-plan.md): the 12-week plan with acceptance criteria.
- [docs/resources.md](docs/resources.md): accounts, local environment, data sources and budget checklist.

## License

MIT
