# sre-diagnosis-agent

Public learning project: an SRE diagnosis agent on public data (RAG, tool calling, evaluation, guardrails, observability).

At the start of every session read `docs/progress.md`: it has the goal, current status, next steps and the rules. Before ending a session, update it (see "How to update" in that file) and commit it with the related code. Ask before pushing.

Commands: `uv sync`, `docker compose up -d`, `uv run ruff check .`, `uv run pytest`, `SRE_AGENT_INTEGRATION=1 uv run pytest`, `SRE_AGENT_INTEGRATION=1 SRE_AGENT_OLLAMA=1 uv run pytest` (also needs a local Ollama), `uv run python -m sre_agent.local_eval`, `uv run python -m sre_agent.ingest_cli <dir>`.

Hard rules: public data only; read-only tools against a local kind cluster only; no secrets in the repo; README must match what actually exists.
