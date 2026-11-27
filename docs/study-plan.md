# 12-week plan

About 10 to 12 hours per week. A week is done when there is something to demo and a number to show, not when the reading is finished.

## Phase 0: foundations (weeks 1-2)

| Week | Work | Acceptance |
|---|---|---|
| 1 | FastAPI, asyncio, pydantic, pytest; Postgres and Redis (connection pool, cache, idempotency keys) | Small API with tests and CI |
| 2 | LLM API: structured output, tool use, streaming, prompt caching, cost accounting (follow the official docs) | Script that calls 2 tools and retries on schema-invalid output |

Status note (2026-11-27): the week 2 acceptance was met on a local Ollama model instead of a paid API. Streaming, prompt caching and dollar cost accounting from the week 2 work list are provider-specific and are not covered by that; token counts per request are recorded instead. Current status with evidence is in [progress.md](progress.md).

## Phase 1: RAG (weeks 3-5)

| Week | Work | Acceptance |
|---|---|---|
| 3 | Chunking, embeddings, pgvector (HNSW), metadata filters, ingestion pipeline | Ingestion script and filtered queries |
| 4 | Hybrid search with RRF, rerank, query rewriting; deliberately create poor-recall cases and debug them | Written debugging notes |
| 5 | Retrieval eval: 40-question set; compare keyword, vector, hybrid, hybrid + rerank | Comparison table in the README |

## Phase 2: agent and evaluation (weeks 6-9)

| Week | Work | Acceptance |
|---|---|---|
| 6 | Hand-written minimal agent loop: tools, step/token budget, error recovery, idempotency | Over-budget runs end with the evidence gathered so far |
| 7 | Rewrite with LangGraph: state, checkpoints, conditional routing, human-approval node | One-page comparison with the hand-written loop |
| 8 | Multi-turn: memory (summary + preferences), clarifying questions, refusal, fallback; 20 multi-turn test cases | Pass rate measured |
| 9 | End-to-end eval: golden set of 80-100; Ragas/DeepEval + LLM-as-judge + manual spot checks; CI regression | Before/after comparison within 5 minutes of a change |

## Phase 3: production and guardrails (weeks 10-11)

| Week | Work | Acceptance |
|---|---|---|
| 10 | Langfuse tracing, cost/latency dashboard, model fallback, rate limiting, caching, concurrency load test | Dashboard screenshot and load-test results |
| 11 | Guardrails: injection regression set, PII redaction, human confirmation for writes; build and wire an MCP server | Injection pass rate and MCP demo |

## Phase 4: packaging (week 12)

README with architecture diagram, evaluation numbers and trade-offs; a 2-3 minute demo video; interview notes on recall debugging, proving a prompt change helped, preventing agent loops, LangGraph vs a hand-written loop, and prompt injection.

## Metrics

| Metric | Target at week 12 |
|---|---|
| Golden set | 80-100 questions across 5 categories (facts, needs tools, needs clarification, should refuse, injection) |
| Retrieval | Hit-rate comparison of the four approaches (measured, not assumed) |
| Regression | Before/after report within 5 minutes |
| Multi-turn | 20 cases with a pass rate |
| Production | Traces, dashboard, load-test results |
| Deliverable | Public repo, demo video, README |

## Out of scope

Training and fine-tuning; multi-agent frameworks (AutoGen, CrewAI) beyond reading the docs; Milvus/Qdrant hands-on; anything touching production systems.
