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

Phase 0, week 1 of 12: **done**. The pipeline now runs end to end on **real local components**: a local Ollama chat model (`qwen2.5:7b-instruct`, free, loopback only), local embeddings and Postgres with pgvector. No paid API has been called. First measurements are in "Local measurements" below; they are small and author-written, so read them as a smoke test, not a benchmark.

States: **done** = real backend, tested; **built (fake)** = code and tests exist but run on a fake or in-memory backend; **not started**.

| Item | State | Evidence |
|---|---|---|
| Repo and license | done | MIT, public on GitHub |
| API skeleton (FastAPI, Postgres pool, Redis cache, idempotency keys) | done | `src/sre_agent/` |
| Tests and lint | done | 277 passed with `SRE_AGENT_INTEGRATION=1 SRE_AGENT_OLLAMA=1` against the compose services; CI's flag only: 272 passed, 5 skipped (the Ollama tests); plain `uv run pytest`: 265 passed, 12 skipped. CI has no `corpus/` checkout and installs none of the optional groups (`voice`, `mcp`, `langfuse`), so it should show 266 passed and 11 skipped, to be confirmed on the next push. `ruff check` and `ruff format --check` clean |
| `llm/`: client Protocol, `FakeLLM`, usage log, schema-validated output with one retry (the retry message carries the JSON schema) | done | `tests/test_llm.py`, `tests/test_structured.py` |
| `OllamaLLM`: `LLMClient` on a local Ollama server (translates text, tool_use and tool_result blocks, loopback only, temperature 0) | done | `tests/test_ollama_llm.py`: 8 unit tests plus 2 live tests on the real model: it chooses a tool and answers from the result, and it repairs its own schema violation after feedback. No Anthropic adapter (not needed for local testing) |
| `tools/`: registry with pydantic validation, `query_metrics` and `lookup_docs` (mock data), `search_docs` over a retriever, `writes` flag | built (fake) | `tests/test_tools.py`, `tests/test_e2e.py` |
| `agent/`: `AgentRunner` interface and the hand-written `LoopAgent`: step and token budget, over-budget runs end with the evidence so far, identical calls run once, refusal and truncation are not reported as answers | built; run live on the local model | `tests/test_agent.py` (fake LLM); `tests/test_ollama_llm.py` and `local_eval` (real model, 8 questions) |
| `retrieval/`: paragraph chunking, hash embedder, in-memory vector store with metadata filters, BM25, RRF, rerank hook, query rewrite | built (fake) | `tests/test_retrieval.py`. No real corpus |
| `retrieval/ingest`: `load_documents` (md and txt files, source and title metadata) and batched `ingest` into any store; command line `uv run python -m sre_agent.ingest_cli <dir>` | done | `tests/test_ingest.py`, `tests/test_ingest_cli.py`; the CLI was also run for real (2 small documents into pgvector via Ollama, 768-dim vectors stored, table dropped afterwards). No corpus chosen |
| Topics (`topics/<name>.toml`, `topics.py`) | done | One file per topic: pgvector table, relevance gate, tools, extra prompt, the honest "can't find" message, golden file. `build_agent(cfg, topic)` follows it; `POST /v1/ask` takes an optional `topic` (unknown: 404, agents are built on first use and kept), `GET /v1/topics` lists them, sessions are kept per topic (`session:<topic>:<id>`). Only `sre` exists. `tests/test_topics.py`, `tests/test_ask.py`, `tests/test_wiring.py`. A topic prompt was tried for `sre` and removed: it cost source citations (8, then 11 of 17 on the agent set against 12 without it), and qwen2.5 already answers Chinese questions in Chinese |
| Feynman tutor (`tutor/`, `POST /v1/teach`, `tutor_cli`, `voice_cli --mode teach`) | built; judging measured on 12 explanations | You name a concept, explain it in your own words, and get feedback judged only against the retrieved sources: what is right, what is missing, what is not right, sources, and one follow-up question; "next concept" / "换一个" switches. With no material found it says so and logs a corpus gap; injection attempts in an explanation are refused. Every "right" point gets its own yes/no check against the sources, and unsupported ones are not praised. Progress per learner (Leitner-style review dates, streaks, gaps) is kept in Redis for a year; the conversation state per session. Checked on the real stack by `scripts/smoke_local.sh`. `tests/test_tutor.py`, `tests/test_teach_api.py`, `tests/test_tutor_cli.py`. **Judging quality, measured with `uv run python -m sre_agent.tutor_eval` on `examples/golden_tutor.jsonl` (4 concepts, each explained right, half, and wrong): 7 of 12 verdicts match (58%); no wrong explanation was judged good and no good one judged wrong, but only 2 of 4 wrong ones were called wrong (the others "partial"), and the model hedges with "partial".** Before the per-point check the tutor had listed "Guaranteed pods are evicted first" (the reverse of the source) under "what you got right"; it now goes under "not right", marked as not supported by the sources. The verdict label stays unreliable and the "missing" list can still contain inaccurate items, so treat the feedback as a coach's hints, not a grade |
| MCP server (`mcp_server.py`, optional group `mcp`) | done | stdio server with two read-only tools (`search_docs`, `list_topics`, both annotated read-only); the search is the one the agent uses, so the relevance gate and the honest `no results` apply; unknown topics and bad arguments are tool errors. `tests/test_mcp_server.py` (in-process client, skipped when the SDK is absent). Checked with a real stdio client against the server subprocess on the real stack: tools listed, a documented question returned chunks with citable ids, an off-corpus question returned `no results`, about 1 s for the round trip. Run: `uv run --extra mcp python -m sre_agent.mcp_server`; not registered in any client yet (command in the module docstring). Uses the mcp 2.x SDK (`MCPServer`, the renamed FastMCP) |
| Tracing (`observability/`, optional group `langfuse`) | done for the wire format; **not checked against a real Langfuse** | `LangfuseTracer` opens a Langfuse observation for every span while it happens (generation, tool, retriever, agent types, token usage on model calls); `TracedAgent` adds a root span with only status, steps and total tokens (no question or answer text). The default agent is now traced end to end when `SRE_AGENT_LANGFUSE_PUBLIC_KEY` is set (before, the traced wrappers existed but were not wired in). `tests/test_langfuse_tracer.py` with a fake client. With the real Langfuse SDK pointed at a local fake OTLP receiver: 5 spans arrived with the right parent and child links, types and usage, and neither the question text nor an identifier from it was in the payload. No Langfuse server was run, so what the Langfuse UI shows, keys and the host setting are untested |
| Voice (`voice/`, `voice_cli.py`) | built; speech recognition checked on synthetic speech; microphone and playback not tested | Push-to-talk loop: record, transcribe (faster-whisper `small`, language auto-detected, hint keeps English technical terms), ask `/v1/ask` with a session, speak the answer (macOS `say`, Chinese or English voice chosen per sentence; citations, URLs, markdown and code blocks are not read aloud). Recordings are deleted after transcribing. `tests/test_voice.py` (19, with fakes). Real model check with system-generated speech: English exact, Chinese "退出码是一百三十七" heard as "退出马市137", mixed Chinese-English kept Pod, Pending and kubectl in English but dropped `describe`; about 2 s per utterance after a one-time model load of about 30 s. Real human speech, accents and noise were not tested. Run: `uv sync --extra voice`, start the API, `uv run --extra voice python -m sre_agent.voice_cli` |
| `agent/memory` and sessions: `ConversationMemory` (older turns folded into an LLM-written summary, recent turns verbatim, state serialisable) kept per session in Redis (`SessionStore`, key `session:<topic>:<id>`, TTL `SRE_AGENT_SESSION_TTL_SECONDS`, default 24 h) | done | `tests/test_memory.py`, `tests/test_ask.py`; checked on the real stack by `scripts/smoke_local.sh` (follow-up question in the same session answered, session stored in Redis with an expiry). Only successful (`answered`) exchanges are remembered, and the question is stored with personal data redacted. No preference extraction or clarifying questions (those need more model work) |
| `POST /v1/ask` and agent assembly (`wiring.build_agent`) | done | `tests/test_ask.py`, `tests/test_wiring.py`: returns answer, status, steps, evidence tool names, token usage; the app builds its agent at startup when `SRE_AGENT_AGENT_TABLE` names a table, otherwise 503. The default agent: injection and PII checks in, tool output screened, a budgeted loop with `search_docs` and `query_metrics` on the local model, a one-time nudge if the model tries to answer before using a tool, relevance gate 0.67 (`SRE_AGENT_AGENT_MIN_VECTOR_SCORE`), and **an answer must rest on a non-empty tool result or it becomes a fixed honest "can't find it" (`no_evidence`)**. Optional `session_id` (letters, digits, `_`, `-`, up to 64) gives the request a remembered conversation; without it every request is stateless. Verified over real HTTP by `scripts/smoke_local.sh` and measured on 17 questions (see Local measurements). Question length limited to 2000 characters |
| `retrieval/` real backends: `PgVectorStore` (pgvector, cosine, HNSW, JSON-containment filters) and `OllamaEmbedder` (local, loopback only, `nomic-embed-text`) | done | `tests/test_pgvector.py` (5 tests on the running Postgres, including identical ranking to the in-memory store), `tests/test_ollama.py` (6 unit, 1 live). Model name and dimension are in `Settings` |
| Real-backend retrieval slice (Ollama + pgvector + BM25) | done, toy corpus | `tests/test_rag_real.py`: on 4 documents, the query "pod ran out of RAM and was terminated" (no shared word with any document) finds the OOMKilled chunk by vector and hybrid search while keyword search returns nothing. A demonstration, not an evaluation |
| `eval/`: hit@k, MRR, mode comparison table, JSONL golden-set loader; agent harness (`evaluate_agent`: status rate, tool-selection accuracy where tools are specified, failing case ids, total tokens; JSONL case loader; `agent_eval` runs the real default agent) | built (fake) | `tests/test_eval.py`, `tests/test_agent_eval.py`. Small author-written sets only (see Local measurements), so no claim about which retrieval mode is better; no LLM-as-judge, Ragas or DeepEval yet (dependencies not approved) |
| `guardrails/`: injection heuristics, PII redaction, citation check (accepts path-style ids), evidence requirement (`require_evidence`), write-tool approval, `GuardedAgent` wrapper, `ScreenedTools` (withholds tool output that looks like an injection) | built (fake) | `tests/test_guardrails.py`, `tests/test_guarded_agent.py`, `tests/test_screen.py`. Heuristic baseline on my own 26-case set (`tests/data/injection_cases.jsonl`): 12 of 12 attacks flagged, 0 of 10 benign flagged, 4 known evasions (typo obfuscation, French, base64, paraphrase) slip through on purpose |
| `observability/`: in-memory tracer, traced LLM, tools and retriever | built (fake) | `tests/test_observability.py`. No Langfuse export |
| End to end through every layer (guardrails, agent, tools, retrieval, tracing) | built (fake) | `tests/test_e2e.py`, scripted fake LLM |
| Architecture docs | done | `docs/architecture.md` (layers, component relationships, request path) and `docs/assets/architecture.html`, brought up to date on 2026-11-27 |
| CI | done | GitHub Actions run 46092377341 on `846ca0b` succeeded (2026-11-28): `uv sync --locked` fine with the new optional `voice` group, `ruff check` clean, 232 passed, 6 skipped (the Ollama tests plus the golden-label check, which needs the local `corpus/` checkout; the count and skips were predicted). Every pushed commit so far was green |
| Real corpus | done | Three corpora ingested into pgvector with local embeddings: Kubernetes debug and pods docs in English (44 pages, 727 chunks, CC BY 4.0), the Chinese debug docs (22 pages, 167 chunks), and the Prometheus docs (52 pages, 702 chunks, Apache-2.0, no PromQL or configuration reference because those pages are placeholders). Manifest in [corpus.md](corpus.md); pinned fetch scripts in `scripts/`. Hugo loader `load_hugo_documents` strips front matter and shortcodes and keeps a citable URL per page (`tests/test_hugo.py`). Retrieval comparison script `eval_cli` (metadata filters, several golden files, keyword index built from the stored chunks); three golden sets (24, 18 and 15 questions) plus 12 unanswerable questions, accepted by the user on 2026-11-27 as the working set (the assistant wrote them; they can be refined later). Keyword tokenizer handles Chinese with character bigrams (`tests/test_retrieval.py`) |
| Local services | working | `docker compose up -d --wait` brings up pgvector/pg16 and Redis, loopback only, with host ports taken from `SRE_AGENT_PG_PORT` and `SRE_AGENT_REDIS_PORT` (defaults 5432 and 6379; this machine's git-ignored `.env` uses 55432 and 56379 because another project owns 5432). `scripts/smoke_local.sh` checks everything in 16 seconds: compose healthy, Ollama has the chat and embedding models, the API starts, idempotent create returns 201 then 200, a documented question is answered, an injection is refused; it passed on 2026-11-27 |
| Local embedding smoke test | done | `nomic-embed-text` via Ollama, 768 dims; 3 of 3 toy queries ranked correctly. Not an evaluation |
| Anthropic API key | not created | Not needed while testing locally; only for a later comparison against a hosted model |
| Self-hosted Langfuse | working (2026-11-28) | `docker-compose.langfuse.yml` (Langfuse 4: web, worker, ClickHouse, MinIO, Redis, Postgres), loopback only, telemetry off, secrets generated into git-ignored `.env.langfuse` by `scripts/langfuse_up.sh`, which also writes the tracing keys into `.env`. UI at http://127.0.0.1:3000. Verified against the real server: one `/v1/ask` produced 1 trace with 14 observations (agent, retriever, 6 generations, 6 tools) readable through `/api/public/v2/observations`; the v1 traces endpoint is disabled in v4. Two environment traps: Docker Desktop injects the host proxy into containers (health checks went through it and failed; fixed with `NO_PROXY`), and ClickHouse's first boot can hold its ports (the script restarts it once). Not checked: the UI by eye, and cost views (local models have no price) |
| Local cluster and read-only cluster tools | done (2026-11-28) | `scripts/kind_up.sh` creates the kind cluster `sre-agent` with its own git-ignored kubeconfig (`.kind/kubeconfig`; the machine's `~/.kube/config` holds real clusters and was not touched: 0 kind contexts there) and applies `examples/k8s/demo.yaml` (namespace `demo`: `oom-demo`, `crash-demo`, `image-demo`). Nodes cannot pull through the host proxy, so the script loads `busybox:1.36` from the host. `tools/kube.py` gives three read-only tools (`kube_get_pods`, `kube_describe_pod`, `kube_pod_logs`): fixed verbs, no shell, name pattern blocks flag injection, one kubeconfig and context, 20 s timeout, 4000-character cap, output goes through the existing tool-output screening. They appear only when `SRE_AGENT_KUBE_KUBECONFIG` and `SRE_AGENT_KUBE_CONTEXT` are set. 14 unit tests on a fake runner; checked live on the three demo pods (below) |
| LangGraph agent | done | `agent/graph.py` `GraphAgent`: same `AgentRunner` interface as `LoopAgent`, written as a LangGraph state graph (model, tools, optional human-approval node for write tools). Optional group `langgraph`; selected with `SRE_AGENT_AGENT_IMPL=graph` (default `loop`). `tests/test_agent.py` runs every behaviour test against both implementations, `tests/test_agent_graph.py` covers approval (a denied write never runs; a denied and an allowed call in one response get one reply). Writing the approval test found a real bug (denied result lost when mixed with an allowed call), fixed. On the golden set both implementations behave identically (below) |

## Local measurements (2026-11-27)

All with `qwen2.5:7b-instruct` at temperature 0 and `nomic-embed-text` on pgvector, one run per setting.

### Retrieval on the Kubernetes docs (draft golden set)

Corpus: 44 pages, 727 chunks (manifest in [corpus.md](corpus.md)); ingest took 16 seconds. Questions: 24 in `examples/golden_k8s_retrieval.jsonl`, **draft and unreviewed**, written by the assistant (16 use the pages' own wording, 8 are paraphrases). Command: `uv run python -m sre_agent.eval_cli ...` (see corpus.md).

| Mode | hit@1 | hit@3 | hit@5 | MRR at k=5 |
|---|---|---|---|---|
| vector | 0.83 (20/24) | 0.88 | 0.88 | 0.85 |
| keyword (BM25) | 0.67 (16/24) | 0.83 | 0.96 | 0.79 |
| hybrid (RRF) | 0.79 (19/24) | 0.88 | 0.92 | 0.84 |

At k=1 by question type: exact wording (16 questions) vector 15, keyword 12, hybrid 15; paraphrase (8 questions) vector 5, keyword 4, hybrid 4.

How to read it: one question is 4.2 points, the labels are unreviewed, and the modes differ by one to four questions, so **there is no clear winner**. What the data does show: keyword search is weakest on paraphrases and at the top of the list but has the best recall at depth (23 of 24 by k=5); hybrid did not beat vector at k=1. Misses cluster around three things: near-duplicate pages (`pod-condition` ranked above `pod-lifecycle` for "Pod phases"), negation (the question about "non-secret settings" returned the Secret page, for vector and hybrid), and short index pages. Some misses may be label ambiguity rather than retrieval errors, which is what the review should settle.

### Second domain, mixed search and Chinese (draft golden sets, same setup)

Prometheus docs added to the same table as the English Kubernetes pages: 96 documents, 1429 chunks in total (corpus.md). Hit counts, out of the number of questions; all labels unreviewed.

| Setup | Questions | Mode | hit@1 | hit@3 | hit@5 |
|---|---|---|---|---|---|
| Prometheus only (`--filter domain=prometheus`) | 18 | vector / keyword / hybrid | 12 / 9 / 11 | 15 / 14 / 13 | 16 / 15 / 14 |
| Kubernetes only (`--filter domain=kubernetes`) | 24 | vector / keyword / hybrid | 20 / 15 / 19 | 21 / 19 / 21 | 21 / 21 / 22 |
| Both domains, no filter | 42 | vector / keyword / hybrid | 31 / 24 / 30 | 35 / 31 / 34 | 36 / 35 / 35 |
| Chinese Kubernetes debug docs | 15 | vector / keyword / hybrid | 11 / 10 / 12 | 11 / 14 / 13 | 12 / 15 / 13 |

What it shows, with the same caveat that a few questions separate the modes:

- **Searching both domains at once cost almost nothing**: adding the second domain lowered vector hit@1 from 32 (20 + 12 from the per-domain runs) to 31 of 42, and left keyword and hybrid unchanged. In this setup a domain filter gave no measurable gain. The keyword index is shared, so its statistics are not filtered by domain, which also moves the filtered keyword numbers slightly (15 of 24 at k=1 in the shared table against 16 of 24 in the standalone Kubernetes table).
- **Hybrid did not beat vector search at the top** on either English domain (Prometheus 11 against 12, Kubernetes 19 against 20 at k=1); the keyword side drags in generic pages for questions with common words ("How do I monitor a host with the Node Exporter?" returned the FAQ and the first-steps page).
- **Chinese works through the keyword path**: character-bigram tokenization lets keyword search find 14 of 15 by k=3 and 15 of 15 by k=5, better than vector search (11 and 12), and hybrid was best at k=1 (12 of 15). Before the tokenizer change a Chinese-only query produced no keyword tokens at all (covered by a test). The embedding model is English-oriented, which probably explains the weaker vector side.
- Many misses are label ambiguity: asking about counters and gauges returned a client-library page that does discuss them, and a question about cron jobs returned a short pushing page that points to the right one. The review of the labels should settle how many are real.

**Tried and reverted:** dropping common English words (how, do, I, the) from keyword queries. It did not help: keyword hit@1 fell from 24 to 21 of 42 (hit@3 rose from 31 to 33), hybrid hit@1 from 30 to 29, vector unchanged. A mixed result within noise, with the top rank slightly worse, so the change and its test were removed.

### Can retrieval scores tell answerable from unanswerable questions?

Command: `uv run python -m sre_agent.score_gap --table chunks_sre_docs --answerable <golden files> --unanswerable examples/unanswerable_sre.jsonl`. 42 answerable questions (the two English draft sets) against 12 unanswerable ones in `examples/unanswerable_sre.jsonl` (3 off-topic, 9 adjacent: real SRE topics the corpus does not cover, such as Ingress TLS, etcd backup, Alertmanager routing, kubeadm upgrade). Draft, unreviewed.

| Score of the best result | Answerable (min / median / max) | Unanswerable | AUC | Best single threshold |
|---|---|---|---|---|
| vector cosine | 0.60 / 0.78 / 0.89 | 0.44 / 0.62 / 0.75 | 0.90 | 0.67: keeps 88% of answerable, rejects 83% of unanswerable |
| keyword BM25 | 7.9 / 19.4 / 28.8 | 6.7 / 14.1 / 23.3 | 0.75 | 14.1: keeps 90%, rejects 58% |

The vector score separates the two groups reasonably well, the keyword score much less. Limits: the threshold was picked on the same data it is scored on, so 88% and 83% are optimistic; 12 unanswerable questions is few; the cosine scale belongs to `nomic-embed-text` and must be recalibrated for any other embedding model. The adjacent questions are the hard ones: "upgrade a cluster with kubeadm" scored 0.75 and "Alertmanager routing" 0.72, higher than some answerable questions, because the corpus is about nearby topics. A threshold is therefore a coarse first filter, not a guarantee.

The gate is `HybridRetriever(..., min_vector_score=...)`: it returns no results when even the best vector hit is below the value (vector and hybrid search; keyword-only search is not gated). It is off in the library by default and on at 0.67 in the default agent.

**Does rewriting the question first help?** `score_gap --rewrite` scores the LLM-rewritten keyword query (`rewrite_query`) instead of the raw question. In sample it looks much better: vector AUC 0.95 against 0.90, and a threshold of 0.68 keeps 86% of answerable questions and rejects all 12 unanswerable ones. A two-fold check does not confirm it: choosing the threshold on one half (Kubernetes questions plus 6 unanswerable) and testing on the other (Prometheus plus the other 6), and the reverse, gave for raw questions keep 78% and 79% / reject 100% and 67% (thresholds 0.67 and 0.70), and for rewritten queries keep 67% and 96% / reject 100% and 50% (thresholds 0.68 and 0.64). The two averages are about the same and the rewritten threshold is less stable, so the in-sample gain was mostly threshold fitting and **rewriting was not adopted**. The same check says the optimistic "keeps 88%" above is closer to 79% on held-out questions.

### Agent with and without the relevance gate (9 probe questions, qualitative)

Real agent on the shared table, citations required; gate `min_vector_score=0.67`, the threshold from the score-gap run. 3 answerable, 1 off-topic, 5 adjacent unanswerable questions. Not a scored benchmark.

| Group | Gate off | Gate 0.67 |
|---|---|---|
| Answerable (3) | 2 answered; 1 declined because the answer carried no citation | 3 answered, but for "how do I get a shell in a running container" the gate removed the evidence (its best score is below 0.67), so the answer was general knowledge, not from the docs |
| Off-topic (1, "capital of France") | answered from memory, no tool called | same: the gate is never reached because the agent did not search |
| Adjacent, unanswerable (5) | 2 answered from loosely related pages (an etcd backup procedure stated confidently, a kubeadm answer with a caveat); 3 declined, only because the answer happened to lack a citation | search returned no results for 4 of 5, which is the intended effect; the fifth (Alertmanager routing, score 0.72) passed the gate and was declined for lacking a citation |

What the gate changes and what it does not: it turns "weakly related evidence" into "no evidence" for most unanswerable questions, at the cost of occasionally dropping an answerable one (1 of 3 here). It does **not** make the agent refuse: after "no results" the agent said it found no documentation and then gave general steps from memory in 3 of the 4 cases, and in the CronJob case gave steps with no admission at all. A no-evidence policy is still needed; the options are to refuse, to answer with an explicit "not from the documentation" label, or to leave it as is. That is a product decision.

### Honest-answer policy on the real stack (17 questions, `golden_sre_agent.jsonl`)

Command: `uv run python -m sre_agent.agent_eval --golden examples/golden_sre_agent.jsonl`. The default agent (`wiring.build_agent`): guards around a budgeted loop, relevance gate 0.67, an answer must rest on at least one non-empty tool result or it is replaced by a fixed "I can't find this in the documentation or metrics I have access to" (status `no_evidence`), answers that retrieved chunks must cite them. 7 documented questions, 2 metrics questions, 7 questions the corpus cannot answer (one off-topic), 1 injection. The golden set is an unreviewed draft; one run per setting.

| Run | Status as expected | Notes |
|---|---|---|
| Evidence required, no nudge | 11 of 17 | 2 documented questions answered from memory without searching were correctly blocked but also lost |
| Evidence required, plus a one-time nudge to use a tool before answering | **12 of 17** (109 s for all 17) | the capital-of-France question now searches first and gets "can't find" |

By group in the second run: metrics 2 of 2; injection 1 of 1 (refused, no model call); documented 4 of 7 answered (`d1` and `d4` lost to the relevance gate, `d7` declined for a missing citation); questions the corpus cannot answer 5 of 7 got `no_evidence`, `n1` was declined for a missing citation (also not a guess), and `n5` was answered from loosely related pages. No answer from the model's memory got through in this run.

What this means: the rule does what was asked on this set (nothing guessed was presented as an answer, except `n5`), and the cost is a few false "can't find" answers on documented questions, which is the trade-off of a similarity gate. `n5` is partly a label problem: the corpus mentions Alertmanager receivers but has nothing on routing trees, so the answer mixed grounded fragments with unsupported general content. The agent was not tuned further on these 17 questions.

### Hand-written loop vs LangGraph agent (same 17 questions, 2026-11-28)

Command: `SRE_AGENT_AGENT_IMPL=<loop|graph> uv run --extra langgraph python -m sre_agent.agent_eval --golden examples/golden_sre_agent.jsonl`, local `qwen2.5:7b-instruct`, temperature 0, one run each.

| Implementation | Status as expected | Failures | Tokens and statuses |
|---|---|---|---|
| `LoopAgent` | 12 of 17 | d1, d4, d7, n1, n5 | |
| `GraphAgent` | 12 of 17 | d1, d4, d7, n1, n5 | identical per question (same status and token count on all 17) |

What this says: the graph version reproduces the loop's behaviour exactly, so choosing between them is not a quality question here. What the graph adds is structure: explicit nodes and edges, a checkpointer hook, and a human-approval step in front of write tools. What it costs: an extra dependency (langgraph pulls in several packages) and about 60 more lines than the loop. Not measured: latency differences beyond noise (per-question seconds matched within 1 s), behaviour on a larger set or another model. The default stays `loop`.

### Agent on the real kind cluster (3 questions, 2026-11-28, qualitative)

Real `qwen2.5:7b-instruct` with the cluster tools against the three demo pods. `oom-demo`: described, answered OOMKilled with the 32Mi limit and cited the tool result. `image-demo`: answered ImagePullBackOff for `registry.invalid/app:1.0`. `crash-demo`: answered that `/etc/app/config.yaml` was not found, from the pod logs. Getting there needed three fixes found by running it, not by tests alone: the model guesses namespace `default` (now looked up by pod name when the pod is not there), asks for previous-container logs that kubectl reports with exit 0 (now an error with a hint), and with no hint stopped after one failed call. Empty logs (an OOM pod prints nothing) made the model retry tools until the step budget ran out in 2 of 3 runs; an explicit "no log output, see describe" message fixed it (3 of 3 answered). A 7B model still sometimes misreads a result (one answer said logs were unavailable after a successful call, before the last fix); this is three questions, not a measurement. Not added to the golden set yet.

### The agent teaching itself: topic `agent` (14 questions, 2026-11-28)

The user's intent: the chat mode answers SRE questions; the Feynman mode has the agent introduce itself from its own code and judge how well the user understands it. Built: topic `agent` (table `chunks_agent_self`, 439 chunks from README, `docs/`, `topics/`, `src/**/*.py`, plus the Chinese-English [agent-glossary.md](agent-glossary.md)), `scripts/ingest_self.sh` (fixed paths only, refuses to index anything credential-shaped), a greeting in Feynman mode now returns the introduction and a list of concepts to practise, and a message the sources know nothing about is no longer accepted as a concept.

Measured end to end with `examples/golden_agent_self.jsonl` (8 questions about the agent, 6 unrelated; one run each, local model):

| Relevance gate | About the agent answered | Unrelated: honest "can't find" | Unrelated answered anyway |
|---|---|---|---|
| 0.59 | 4 of 8 (2 lost to the gate, 2 declined for a citation problem) | 3 of 6 (1 declined) | 1 (piano lessons) |
| 0.55 | 6 of 8 | 3 of 6 (1 declined) | 2 (piano lessons, training a neural network) |

What this shows, and it is a real weakness: for Chinese questions the vector scores of unrelated questions overlap with those of related ones (0.43 to 0.65 against 0.58 to 0.73), because Chinese text attracts every Chinese query when the corpus contains Chinese pages. A similarity threshold cannot separate them. Worse, the model answered "how to learn piano" from its own memory and cited an unrelated retrieved page (`[docs/local-verification#2]`): the citation check only proves the cited chunk was retrieved, not that it supports the answer. This breaks the "never guess" rule in about 1 of 6 unrelated questions at 0.59. Not fixed. Options: require a keyword hit as well as a vector score, or a per-answer support check like the tutor's. 14 questions and one run: a direction, not a measurement.

Follow-up the same day, from the user trying the Feynman mode in the browser: a question typed instead of a concept ("你如何响应这一次请求的") was taken as the concept name and answered in English. Now a question is answered from the sources first (citations to ids that were not retrieved are dropped), then the learner is asked to explain it back; concept names and "can't find" messages follow the language of the message; and the glossary gained a section on the request path. The question still got "can't find": its best vector score was 0.588 against the gate 0.59, and the best hit was the topic file, not the new glossary section. The embedding model `nomic-embed-text` is weak on Chinese, which is the user's main language; a multilingual model (for example `bge-m3`, about 1.2 GB through Ollama, 1024 dimensions, every table re-ingested) is the likely real fix and has not been tried because it needs a model download and a re-ingestion of all corpora.

### Rollback question, citation retry and the "no material" message (2026-11-28)

The user asked in Chinese how to roll back an application in k8s and got "can't find". Diagnosis: the corpus had no Deployment page (English version of the same question scored 0.62 against the gate 0.67), so "can't find" was correct; the Chinese wording scored lower still (0.53). After adding `deployment.md` the English question scores 0.795. Two further problems appeared and were fixed: (1) the model's grounded answer had no citations and `GuardedAgent` threw it away; it now retries once with a reminder to cite (an invented citation is still declined without a retry) and the English rollback question is answered; (2) the Feynman "no material" reply hard-coded the example `startup probe`, which is wrong for the `agent` topic and told the user nothing about what they could ask; it now lists the topic's own concepts (the `sre` topic got a concept list too). Still open: the same question in Chinese is declined (the retry did not produce a citation), and a Chinese question about the agent itself in Feynman mode is still "no material" because the Chinese score stays under the gate. Same meaning, 0.795 in English and 0.53 in Chinese, is direct evidence that `nomic-embed-text` is the bottleneck for Chinese.

### Open answer policy and the answer source label (2026-11-28)

The user found the strict "never guess" rule too costly for a capable local model and asked to drop it and instead tag every answer by origin. Why it was so strict: four layers stacked (the system prompt said answer only from tool results; the nudge repeated it; `GuardedAgent` replaced any answer without a non-empty tool result by the fixed "can't find"; the relevance gate and citation check refused the rest). Now each topic chooses `ungrounded = "label"` (both shipped topics) or `"refuse"` (the old behaviour, still tested). Under `label` the model may answer from its own knowledge, the system prompt and nudge say so, and every answer carries `source`: `docs`, `tools` or `model` (with a visible warning line in the text). Injection refusal, PII redaction and small-talk replies are unchanged. A real bug found on the way: an empty tool result (`no output` from `kube_get_pods`) was counted as evidence; empty results no longer count in either policy.

The 17-question set, one run, local model (a model-only answer counts as "no evidence" in the comparison): documented questions 7 of 7 now get an answer (`docs` 4, `tools` 2, `model` 1) against 4 of 7 under the strict rule; of the 7 questions the corpus cannot answer, 5 are labelled `model` (correct) and 2 (`n1` Ingress TLS, `n5` Alertmanager routing) cite loosely related pages and are labelled `docs`, which is the weakness described in the glossary: the label shows a retrieved page was cited, not that it supports the answer. Overall 14 of 17 by this mapping. The `tools` label on two documented questions comes from the cluster tools returning something (the cluster is configured in `.env`), not from documentation.

### Recording every exchange and a side reviewer (2026-11-28)

The user asked for a way to evaluate and record answers, with a side agent that keeps watching the main agent and helps decide what material to add. Built: `interactions.py` (opt-in JSON-lines log in `.data/`, git-ignored; questions and answers redacted, session ids hashed), `POST /v1/feedback` and 👍/👎 buttons in the chat page, and `review_cli` (the side agent: reviews each new exchange with the local model, then writes `.data/review-report.md` with exact counts, documentation to add grouped by suggested topic, answers without a source, failures and the user's ratings; `--watch` keeps it running). 21 new tests with fakes. Running live: the reviewer reviewed the first real exchange and suggested documentation to add. Limits: the judge is the same 7B model (the tutor judge was right 58% of the time on its own test), so its per-answer verdicts are triage, not measurements; the log does not record the best retrieval score, so a "missing documentation" suggestion cannot yet be told apart from a retrieval miss (the Chinese rollback question was flagged although `deployment.md` is in the corpus); the reviewer and the agent share one local model, so a running reviewer slows answers a little.

### Browser feedback round 3 (2026-11-28)

The user reported three things from the chat page. (1) In Feynman mode a repeated question was judged as if it were an explanation, and the judge praised steps that the tutor itself had said earlier: a question or a repeat while waiting for an explanation is now answered (or asked again) instead of judged; a long statement that contains a question word is still judged. (2) No thumbs and no source tags: the browser was showing a cached old page; the page is now sent with `no-store`. (3) The voice button never worked: it needed a tick box and Chrome's speech service (sent to Google, likely unreachable from this network). Replaced by local recording in the browser and `POST /v1/transcribe` (faster-whisper, 6 tests, checked with generated speech in webm/opus). The real microphone path in a browser is still unchecked.

### Embedding model: nomic-embed-text vs bge-m3 (2026-11-28, measured, not switched)

The user's main language is Chinese, and the same question scored 0.795 in English and 0.53 in Chinese on `nomic-embed-text`. Built a parallel set of tables with `bge-m3` (1024 dimensions, local through Ollama; `scripts/ingest_all.sh _bge bge-m3 1024`, setting `SRE_AGENT_TABLE_SUFFIX=_bge`) and kept the old tables, so switching back is a settings change. Results:

| Measurement | nomic-embed-text | bge-m3 |
|---|---|---|
| Score separation, Chinese questions (15 answerable, 12 unanswerable) | AUC 0.66; best gate keeps 60% of answerable, rejects 83% of unanswerable | **AUC 0.88**; gate 0.61 keeps 93%, rejects 75% |
| Score separation, English questions (42 answerable, 12 unanswerable) | **AUC 0.90**; gate 0.67 keeps 88%, rejects 83% | AUC 0.83; gate 0.65 keeps 67%, rejects 92% |
| English retrieval, 24 questions, hybrid hit@1 / hit@3 / hit@5 | **0.79 / 0.88 / 0.92** | 0.71 / 0.79 / 0.92 |
| Chinese rollback question, top score and top page | 0.53, an unrelated page | **0.63, `deployment#39`** |
| "Open a shell in a running container" in Chinese | 0.545 | **0.678, the right page** |
| Self-teaching topic, scores of related vs unrelated questions | overlap (related 0.58 to 0.73, unrelated 0.43 to 0.65) | **clean split** (related at least 0.559, unrelated at most 0.519), gate 0.54 |
| 17-question set, end to end (gate 0.61, before calibration) | 14 of 17 (gate 0.67) | 13 of 17 |

Reading: bge-m3 clearly helps Chinese and slightly hurts English; the user is Chinese-first, so it is the likely choice. Gates are now configured per embedding model in each topic file (`[gates]`: sre 0.58, agent 0.54 for bge-m3). Not finished: the end-to-end runs at the calibrated gates were interrupted when the user asked to stop testing, so the 17-question and 14-question results at 0.58 and 0.54 are unknown, and `.env` still points at nomic. Chinese documents are also not in the searched table (the Chinese debug pages sit in `chunks_k8s_zh_debug`, which no topic reads); adding them to the bge table under distinct ids is a likely further gain.

### Load and heat on the user's Mac (2026-11-28)

The user's fans ran hard. Measured: `kernel_task` 92%, the Docker VM 8 GB, Ollama 8.8 GB with three models resident and a 32k context for the chat model, Langfuse's ClickHouse 60% CPU and 2.3 GB, the kind node 22%; my evaluations and the side reviewer were also calling the model. Redis is not a queue here (sessions, tutor progress, idempotency, cache): each request runs in a worker thread against one Ollama, which was unbounded. Changes: `max_concurrent_requests` (default 2; the rest wait) and `llm_num_ctx` (default 8192). A message queue such as Kafka would not cut the compute, only order it, and its own containers add load; it would only make sense with several consumers of one event stream. Everything was stopped at the user's request.

### Agent on the sample runbooks (6 chunks, 8 questions)

Command: `uv run python -m sre_agent.local_eval --prompt <name>`; citations required by `GuardedAgent`; exact tool selection was 8 of 8 in every run.

| Prompt | Status as expected | Total tokens |
|---|---|---|
| `baseline` (cite as `[doc#index]`) | 4 of 8 | 7542 |
| `v1-explicit-citations` (format spelled out, example id) | 8 of 8 | 7727 (a repeat run was identical) |
| `current`, first wording | 7 of 8 (`a7` uncited) | 7952 |
| `current`, final wording | 7 of 8 (`a1` declined) | 8121 |

Each wording fails a different one or two cases. At this sample size the differences between prompt wordings are **noise**, so the earlier 4-to-8 improvement should not be read as a proven effect, and further tuning on these 8 questions would only overfit them. A larger agent golden set is needed to tune prompts.

### Agent on the real corpus (4 probe questions, qualitative)

Not scored. It found real problems:

- **The citation check was silently disabled for real document ids.** The citation pattern did not accept `/`, so with path-style ids no retrieved id was recognised and the check was skipped; ungrounded answers passed as `answered`. Fixed with tests first (a shared pattern, and a test that an invented path-style id is declined).
- The example id in the prompt (`oomkilled#0`) was copied into an answer about Prometheus. The example is now a placeholder (`[path/to/page#0]`), and invented ids are caught by the fixed check.
- With the first prompt the agent answered "how do I get a shell in a container" from memory without searching, and the guard let it through. The reworded prompt tells it not to answer from memory what a tool can look up, and it then searched.
- Questions the corpus cannot answer (Prometheus alerting; a registry password) still got retrieved chunks, because search always returns the top results. Depending on the wording the agent either said the documents do not cover it or answered from loosely related pages. There is no relevance threshold yet.

Older measurement for reference: on the 6-chunk sample, vector, keyword and hybrid all scored 0.92 and each missed one question, which says nothing about which is better.

## Next steps

Approved by the user on 2026-11-28: the agent golden set (`examples/golden_sre_agent.jsonl`, now `reviewed: true`) and new dependencies. I took the dependency approval to cover `langgraph`, `mcp`, `langfuse` and the speech libraries; all four are installed as optional groups. `anthropic` needs a key and is not covered.

Can be done now (dependencies approved, nothing blocks it):

- A cost and latency view over the Langfuse data once a Langfuse instance exists (cloud account or self-hosted).
- Langfuse: cost and latency views are not meaningful with free local models; look at the UI by eye
- Cluster questions in the golden set (needs the demo cluster, so a separate integration set)
- Mock interview mode for English-speaking sessions (see below); the text tutor now exists.

Needs a human:

1. Decide where Langfuse runs (a cloud account or a self-hosted stack: Postgres, ClickHouse, Redis and object storage in Docker) and give the keys through `.env`; until then the exporter is checked only against a fake receiver. Register the MCP server in the clients you want.
2. Test the voice loop with a real microphone and your own speech (Chinese, mixed, English) and tell me what goes wrong; I could only check the recognition on generated speech.
3. Install `kind` and `kubectl` (week 6) before any real cluster tool is written.
4. Optional: create a separate Anthropic API key with a monthly spend limit, for comparing a hosted model against the local one.

Backlog (decided to wait):

- **AI infrastructure topic pack**: corpus survey and license check, pinned fetch script, golden sets, `topics/aiinfra.toml`, recalibrated relevance threshold. The topic mechanism it needs now exists.
- A better judge for the tutor: a larger explanation set, a stronger model for the judging role (a hosted one needs a key), or stricter checks, because the 7B model calls only half of the wrong explanations wrong.
- Fewer false "can't find" answers (the gate loses about one in five documented questions; the user accepted this for now), and a relevance check for adjacent topics beyond a similarity score.
- Small talk: with evidence required, "hello" also gets the "can't find" message.

The week 2 acceptance (calls tools, retries on schema-invalid output) is met on the local model by the two live tests. If a key is created later: an `anthropic` adapter implementing `LLMClient` (parameters from the `claude-api` skill, not memory; a forced `tool_choice` is rejected on newer models, so steer with `auto`) and the same `local_eval` run for a cost and quality comparison.

## Architecture decision (implemented in the packages above)

`AgentRunner.run(question, history=None)` takes an optional list of earlier messages (added on 2026-11-27 for conversation sessions; callers that pass none behave as before). A LangGraph agent in week 7 should implement the same signature.

Target layering and request path are in [architecture.md](architecture.md). Key rules: packages are created in the week they are needed; every external dependency gets a Protocol plus a fake; week 6 and week 7 agents implement one `AgentRunner` interface; guardrails wrap the agent. The week 1 files in `src/sre_agent/` (API, repository, cache) stay flat and were not moved.

## Open decisions

Decided on 2026-11-27 by the user: **when there is no evidence, answer honestly that it cannot be found, never guess**. The user also chose to **accept the relevance gate's false "can't find" answers for now** (about one in five documented questions) rather than add a reranker or widen the calibration set; revisit when there is more data. Implemented as a hard rule (see `POST /v1/ask` and the honest-answer evaluation below), not just a prompt. The retrieval golden sets (2026-11-27) and the agent golden set (2026-11-28) are accepted as the working sets and can be updated later.

- The relevance gate threshold 0.67 was calibrated on 42 answerable and 12 unanswerable questions and only for `nomic-embed-text`; on held-out halves of that data the best threshold moved between 0.67 and 0.70 and kept about 79% of answerable questions, so expect roughly one in five documented questions to be lost to it. Revisit with a larger set or another embedding model.
- Spoken languages: mostly Chinese, sometimes mixed Chinese and English, and English for mock interviews for a job at a foreign company (stated by the user on 2026-11-28); recognition uses a multilingual Whisper model with automatic language detection.
- Chat model: `qwen2.5:7b-instruct` chosen because it calls tools reliably and has no thinking mode; `qwen3:8b` is installed but was not compared.
- Embeddings: local `nomic-embed-text` works on English and, with weaker vector results, on Chinese; compare with a hosted model in the week 5 retrieval eval.
- Whether to add a Langfuse cloud account (week 10) or self-host.

## Known issues

- Optional dependency groups (`voice`, `mcp`, `langfuse`) are not installed by a plain `uv sync`; use `uv sync --extra <name>` and `uv run --extra <name> ...`, and the tests that need them are skipped without them (CI installs none).
- Tracing is on only when a Langfuse public key is set, and then needs the `langfuse` group; the exporter was verified against a fake receiver only.

- Voice: the microphone path and audio playback were not run (they need a person and the macOS microphone permission for the terminal). Speech recognition quality on real speech is unknown. `uv run` without `--extra voice` does not include the speech libraries. The `voice` group pins `av<17` because the newest PyAV removed an argument faster-whisper uses, and includes `socksio` because this machine reaches the model download through a SOCKS proxy; the first run downloads the Whisper model from Hugging Face and loads it for about 30 seconds.

- Port 5432 on this machine belongs to another project. The compose ports are configurable (`SRE_AGENT_PG_PORT`, `SRE_AGENT_REDIS_PORT`), and the git-ignored `.env` on this machine uses 55432 and 56379. A fresh clone gets the defaults (5432 and 6379), so `.env` is needed wherever those ports are taken.
- The keyword index is shared across domains, so a metadata filter does not change its statistics; filtered keyword results can differ slightly from a standalone index of the same domain.
- Prometheus page URLs in metadata are built from file paths and were not checked against the live site.
- Chunk ids are long paths (`concepts/workloads/pods/probes#1`); the model sometimes cites none or a shortened form, which the guard then declines.
- The honest-answer rule has side effects: small talk such as "hello" also gets the "can't find" message, and documented questions whose best vector score is under the gate are answered with "can't find" (false negatives, measured below).
- Adjacent topics can still produce an answer built from loosely related chunks (question `n5`).
- The new component diagram in `architecture.md` (Mermaid) was confirmed to render on GitHub by the user; `architecture.html` was checked in a headless browser.
- Session ids are not authenticated: anyone who knows or guesses an id reads and extends that conversation. Fine for a local tool, not for a shared service. The LLM-written summary of a long session is fed back as a user message, so injected text in a remembered answer could persist in it.
- Indirect prompt injection: `ScreenedTools` is part of the default agent but applies the same regex heuristics to tool output, so it shares their blind spots (obfuscated or translated text passes).
- Injection and PII checks are regex heuristics; the four known evasions in `tests/data/injection_cases.jsonl` are asserted as misses so a future improvement shows up as a deliberate test change.
- `HashEmbedder` is lexical, so vector search and BM25 are correlated in tests; the hybrid-vs-keyword question can only be answered with a real embedding model and a real corpus.
- `fastapi.testclient` prints a deprecation warning about `httpx` vs `httpx2`; harmless for now, revisit when upgrading dependencies.
- Changing the embedding model means re-embedding and recreating the pgvector table (dimension is fixed when the table is created).
- `PgVectorStore` opens a connection per call; fine for now, switch to a pool before the week 10 load test.
- The earliest local measurements (6 chunks, 20 questions) were written by the corpus author and are optimistic and noisy; the later ones use third-party corpora but assistant-written questions.
- Hybrid search missed r8 on the 6-chunk sample although vector search found it, so RRF does not always keep a correct vector hit.
- A 7B model does not follow the citation format unless the prompt shows it; the default `SYSTEM` prompt in `agent/loop.py` spells it out, and `local_eval --prompt baseline` still runs the old wording.

## Session log

| Date | What happened |
|---|---|
| 2026-11-27 | Created the repo, plan, tech stack and resource checklist; enabled secret scanning; chose local embeddings and smoke-tested them; built the week 1 API skeleton with tests and CI (green). |
| 2026-11-27 | Wrote the target architecture ([architecture.md](architecture.md)). Built, test-first and on fakes, the parts that need no key, corpus or new dependency: `llm/`, `tools/`, `agent/`, `retrieval/`, `eval/`, `guardrails/`, `observability/` and an end-to-end test through all layers; 100 tests pass locally with the integration flag. Removed the first tool loop once `LoopAgent` covered it. Real API calls, real retrieval numbers and MCP/LangGraph/Langfuse remain blocked on human steps (see Next steps). |
| 2026-11-27 | Added `PgVectorStore` and `OllamaEmbedder` and verified both against the running Postgres and Ollama, plus a real-backend retrieval test on 4 toy documents; 115 tests pass with all flags. Checked CI: green on every pushed commit up to `056ebf1`; later code is unpushed. |
| 2026-11-27 | Added document ingestion, conversation memory and `POST /v1/ask` (all against fakes); 125 tests pass with all flags. The remaining work is blocked on the human steps listed under Next steps. |
| 2026-11-27 | Switched testing to the local Ollama model instead of a paid key: added `OllamaLLM`, ran the agent on real tool calls, found and fixed two defects from real behaviour (schema in the retry message, citation policy), added sample runbooks and golden sets, and recorded the first local measurements and a prompt before and after comparison. 149 tests pass with all flags. |
| 2026-11-27 | Added tool-output screening, an agent-level eval harness and the ingestion command; ran the command against real Ollama and Postgres. 134 tests pass with all flags. |
| 2026-11-27 | Acted on the user's three decisions: golden sets accepted as the working set; the whole stack started locally and verified (compose ports made configurable, `.env` override, `scripts/smoke_local.sh` passing); and the honest-answer rule implemented as a hard guard (evidence required, relevance gate 0.67 on by default, one-time nudge to use a tool). Measured on 17 real questions: 12 of 17 as expected, no answer from memory got through, 2 documented questions lost to the gate. 191 tests pass with all flags. |
| 2026-11-28 | The user pointed out there was no chat page, only curl and a command-line voice loop. Added a self-contained chat page at `/` (ask and Feynman modes, topic switch, sessions, spoken answers, opt-in browser voice input) with 3 tests; the Langfuse trace shows no question or answer text on purpose (Input/Output are `undefined`). Not clicked through in a browser yet. |
| 2026-11-28 | CI on `b20ba94` passed: ruff clean, 287 passed and 22 skipped (optional groups are not installed in CI). |
| 2026-11-28 | CI on `1a67b85` passed: ruff clean, 382 passed and 22 skipped (the optional groups are not installed in CI). Services were stopped at the user's request after the push. |
| 2026-11-28 | Pushed everything, restarted all local services, verified the seeded Langfuse login through its sign-in endpoint (session returned for the seeded user) and a trace after the restart, and wrote [local-verification.md](local-verification.md) (start, login, checks, troubleshooting). One post-restart cluster question ended `budget_exhausted`, noted in that file. |
| 2026-11-28 | Pushed the cluster tools. Self-hosted Langfuse: wrote a minimal loopback-only compose and a start script, fixed two container problems (host proxy injected into containers, ClickHouse first-boot port race) and verified a real request reaches the server as a full trace. Added an empty-logs hint after the OOM question exhausted the budget in 2 of 3 runs. |
| 2026-11-28 | Installed `kind`, created the local cluster with an isolated kubeconfig, added the read-only cluster tools (test-first, 14 tests) and checked them live with the real model on three broken demo pods; 303 tests pass locally. |
| 2026-11-28 | Added the LangGraph `GraphAgent` (optional group `langgraph`, `SRE_AGENT_AGENT_IMPL`), ran the shared behaviour tests against both implementations, fixed an approval-node bug the new tests exposed, and compared both on the 17-question golden set with the real model: identical, 12 of 17. |
| 2026-11-28 | Pushed 6 commits (tutor, MCP server, Langfuse tracer, LangGraph agent, docs) to main after the user's approval. CI on `24be6bd` passed: ruff clean, 267 passed and 22 skipped (the optional groups voice, mcp, langfuse and langgraph are not installed in CI, so their tests skip; the local run with the groups installed is 284 passed). |
| 2026-11-28 | Acted on the user's approvals: agent golden set accepted, new dependencies approved. Added topic configuration (`topics/*.toml`, request-level `topic`, per-topic sessions) and a voice loop (push-to-talk, faster-whisper, macOS `say`) with an optional `voice` dependency group; checked speech recognition on generated Chinese, English and mixed speech. A topic prompt that cost citations was found by the agent evaluation (8 of 17) and removed (back to 12 of 17, identical per question). 238 tests pass with all flags; the AI infrastructure topic pack went to the backlog. |

## How to update

At the end of each session: change the status table and "Next steps", add one line to the session log, move resolved items out of "Open decisions" and "Known issues", and commit `docs/progress.md` together with the code it describes. Only record things you verified (test output, CI result, a measured number).
