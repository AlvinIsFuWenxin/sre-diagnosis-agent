# sre-diagnosis-agent

Public learning project: an SRE diagnosis agent on public data (RAG, tool calling, evaluation, guardrails, observability).

At the start of every session read `docs/progress.md`: it has the goal, current status, next steps and the rules. Before ending a session, update it (see "How to update" in that file) and commit it with the related code. Ask before pushing.

Commands: `uv sync`, `docker compose up -d`, `uv run ruff check .`, `uv run pytest`, `SRE_AGENT_INTEGRATION=1 uv run pytest`.

Hard rules: public data only; read-only tools against a local kind cluster only; no secrets in the repo; README must match what actually exists.
