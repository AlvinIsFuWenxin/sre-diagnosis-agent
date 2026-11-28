# Architecture

Target architecture and the request path. Status marks what exists today; everything else is planned for the week shown. Update the status when a module lands. The authoritative status table is in [progress.md](progress.md). An interactive version of the same diagrams: [assets/architecture.html](assets/architecture.html) (open in a browser).

## Layers

Green = verified against a real backend (api, Redis, Postgres, the local Ollama chat client, pgvector retrieval with Ollama embeddings). Blue = built and tested, but only on fakes, mock data or a small sample. Dashed boxes and lines = not started or planned. Purple = validation or approval gate.

```mermaid
flowchart TB
    client(["Client - curl or UI"])
    api["api - FastAPI<br/>/v1/ask /v1/incidents"]
    guard{{"guardrails<br/>in - injection, PII<br/>out - citations, write approval<br/>tool output screening"}}
    agent["agent<br/>AgentRunner - hand-written loop and LangGraph version built<br/>step and token budget"]
    llm["llm<br/>interface, Ollama client, fake, usage log"]
    retr["retrieval<br/>chunk, hybrid search, RRF, ingest"]
    tools["tools<br/>pydantic-validated, read-only, mock data plus search_docs"]
    mcp["mcp_server - W11<br/>exposes search_docs"]
    mcpc(["MCP client"])
    evalm["eval<br/>golden set replay, offline"]
    redis[("Redis<br/>idempotency, rate limit, cache")]
    pg[("Postgres + pgvector<br/>chunks, runs, notes")]
    kind["kind cluster - W6<br/>local, read-only context"]
    obs["observability - W10<br/>one span per llm, tool, retrieval call, sent to Langfuse"]

    client -->|"HTTP"| api
    api -->|"request"| guard
    guard -->|"pass"| agent
    agent -->|"messages"| llm
    agent -->|"search"| retr
    agent -->|"tool call"| tools
    mcpc -.->|"MCP - planned"| mcp
    mcp -.->|"shared registry - planned"| tools
    tools -.->|"kubectl read-only - planned"| kind
    retr -->|"pgvector"| pg
    llm -.->|"response cache - planned"| redis
    api -->|"idempotency, cache - rate limit planned"| redis
    evalm -.->|"same AgentRunner interface"| agent

    classDef done fill:#d9f1ed,stroke:#0f766e,stroke-width:2px,color:#14202b
    classDef built fill:#dbe8f7,stroke:#2563a8,stroke-width:2px,color:#14202b
    classDef plan fill:#ffffff,stroke:#55677a,stroke-dasharray:5 4,color:#14202b
    classDef gate fill:#ece7fa,stroke:#6d4fc2,stroke-width:2px,color:#14202b
    class api,redis,pg done
    class llm,retr done
    class agent,tools,evalm,obs built
    class mcp,mcpc,kind,client plan
    class guard gate
```

What exists, module by module: `llm` has the interface, a fake, a usage log and `OllamaLLM`, a real local client (loopback only); there is no Anthropic adapter. `retrieval` has `PgVectorStore` and `OllamaEmbedder`, both tested against the real services, plus an ingestion function and command and a loader for Hugo-style docs; real corpora (Kubernetes docs in English and Chinese, and the Prometheus docs, see [corpus.md](corpus.md)) are ingested into pgvector, and keyword search handles Chinese with character bigrams. `HybridRetriever` has a relevance gate (`min_vector_score`, 0.67 in the default agent) that returns no results when even the best vector hit is weak. The default agent follows the rule decided on 2026-11-27: an answer must rest on a non-empty tool result, otherwise `GuardedAgent` replaces it with an honest "I can't find this" (status `no_evidence`); a loop nudge sends a model that tries to answer before using any tool back to look it up once. Its default test setup is in-memory with a hash embedder. `tools` are mock data except `search_docs`, which wraps whichever retriever it is given. `agent` was run live on the local model and measured on a small sample (see [progress.md](progress.md)). `observability` has an in-memory tracer and an optional Langfuse tracer (verified against a self-hosted server, `docker-compose.langfuse.yml`). `guardrails` are regex heuristics. `POST /v1/ask` returns 503 unless an agent is passed to `create_app` or `SRE_AGENT_AGENT_TABLE` is set, in which case the app builds the default agent (`wiring.build_agent`: guards around the loop, `search_docs` over that table, local Ollama model) at startup. `topics/<name>.toml` decides which table, tools, relevance gate and honest message an agent has, and `POST /v1/ask` can name the topic. A voice loop (`voice/`: push-to-talk recording, faster-whisper, macOS `say`) sits outside the API and talks to `/v1/ask` over loopback. `ConversationMemory` is connected to `/v1/ask` through an optional `session_id`: the session is stored in Redis with a TTL, and `AgentRunner.run` takes an optional `history`. `mcp_server` is a read-only MCP server over the doc search and topic list. `tools/kube.py` gives three read-only Kubernetes tools (get pods, describe, logs) against a local kind cluster. `agent/graph.py` is an optional LangGraph version of the agent.

Dependencies point down only: `api` knows `guardrails`; `agent` knows the three interfaces `llm`, `retrieval`, `tools`. There is one tool registry; the MCP server is a second way out of it. `eval` replays the golden set through the same `AgentRunner` interface and is not in the request path.

## Components and their relationships

Three kinds of relationship, all visible in the code: **implements** (a class satisfies an interface such as `AgentRunner`, `LLMClient`, `ToolSource`, `Embedder`), **wraps** (a decorator holds another object of the same interface and adds behaviour; they can be stacked in any order and each layer is optional), and **calls** (one component uses another). The same picture as an interactive SVG is in [assets/architecture.html](assets/architecture.html).

```mermaid
flowchart TB
    subgraph entry["Entry points"]
        api["api - main.create_app<br/>/v1/ask /v1/incidents"]
        evalx["eval<br/>evaluate_agent, evaluate_retrieval"]
        scripts["scripts<br/>local_eval, ingest_cli"]
    end
    subgraph agentg["Agent - AgentRunner"]
        guarded["GuardedAgent<br/>refuse injection, redact PII, check citations"]
        loop["LoopAgent<br/>budget, evidence, identical calls once"]
        memory["ConversationMemory<br/>per session, state in Redis"]
        langgraph["LangGraph agent (optional)"]
    end
    subgraph llmg["LLM stack - LLMClient"]
        tracedllm["TracedLLM"]
        logged["LoggedLLM"]
        ollamallm["OllamaLLM"]
        fake["FakeLLM"]
        anth["AnthropicLLM - optional"]
    end
    subgraph toolg["Tool stack - ToolSource"]
        screened["ScreenedTools<br/>withholds injected output"]
        guardedreg["GuardedRegistry<br/>write approval"]
        tracedtools["TracedTools"]
        registry["ToolRegistry<br/>pydantic validation"]
        mock["query_metrics, lookup_docs<br/>mock data"]
        searchdocs["search_docs"]
    end
    subgraph retrg["Retrieval"]
        tracedretr["TracedRetriever"]
        hybrid["HybridRetriever<br/>vector, keyword, RRF"]
        embedder["Embedder<br/>OllamaEmbedder, HashEmbedder"]
        store["vector store<br/>PgVectorStore, InMemoryVectorStore"]
        bm25["BM25Index"]
    end
    ollama[("Ollama server<br/>local, loopback only")]
    pg[("Postgres + pgvector")]
    tracer["InMemoryTracer"]
    mcp["mcp_server - W11"]
    kind["kind tools - W6"]
    langfuse["Langfuse (self-hosted)"]

    api -->|"holds an AgentRunner"| guarded
    evalx -.->|"offline replay"| guarded
    guarded -->|"wraps"| loop
    langgraph -.->|"alternative to"| loop
    loop -->|"calls"| tracedllm
    tracedllm -->|"wraps"| logged
    logged -->|"wraps"| ollamallm
    logged -->|"or"| fake
    logged -.->|"or - planned"| anth
    memory -->|"uses LLMClient"| tracedllm
    loop -->|"calls"| screened
    screened -->|"wraps"| guardedreg
    guardedreg -->|"wraps"| tracedtools
    tracedtools -->|"wraps"| registry
    registry -->|"holds"| mock
    registry -->|"holds"| searchdocs
    searchdocs -->|"calls search"| tracedretr
    tracedretr -->|"wraps"| hybrid
    hybrid -->|"embed"| embedder
    hybrid -->|"add, search"| store
    hybrid -->|"keyword"| bm25
    embedder -->|"HTTP"| ollama
    ollamallm -->|"HTTP"| ollama
    store -->|"SQL"| pg
    tracedllm & tracedtools & tracedretr -->|"spans"| tracer
    tracer -.->|"export - planned"| langfuse
    mcp -.->|"shares - planned"| registry
    kind -.->|"registers tools - planned"| registry

    classDef done fill:#d9f1ed,stroke:#0f766e,stroke-width:2px,color:#14202b
    classDef built fill:#dbe8f7,stroke:#2563a8,stroke-width:2px,color:#14202b
    classDef plan fill:#ffffff,stroke:#55677a,stroke-dasharray:5 4,color:#14202b
    classDef gate fill:#ece7fa,stroke:#6d4fc2,stroke-width:2px,color:#14202b
    class api,scripts,ollamallm,registry,searchdocs,hybrid,embedder,store done
    class evalx,loop,langgraph,mcp,langfuse,memory,tracedllm,logged,fake,tracedtools,mock,tracedretr,bm25,tracer built
    class anth,kind plan
    class guarded,screened,guardedreg gate
```

How to read it: `LoopAgent` depends only on the two interfaces `LLMClient` and `ToolSource`, so the LangGraph agent or a hosted-model client can replace the current ones without touching the rest. `search_docs` is the single place where retrieval is attached to the agent. The two Ollama arrows are the only network calls the project makes by default, and both are restricted to loopback.

## One request

```mermaid
flowchart LR
    q(["Question"]) --> inchk{{"Input check<br/>injection, PII"}}
    inchk -->|"pass"| decide["LLM decides<br/>tool or answer"]
    inchk -->|"injection"| refuse["Refuse"]
    decide -->|"tool call"| run["Run tool<br/>read-only allowlist"]
    run -->|"result appended to context"| decide
    run -->|"write action"| approve{{"Human approval"}}
    decide -->|"answer ready, or budget spent"| outchk{{"Output check<br/>citations traceable"}}
    outchk -->|"pass"| ans(["Answer with citations"])
    outchk -->|"no evidence"| decline["Decline to answer"]

    classDef gate fill:#ece7fa,stroke:#6d4fc2,stroke-width:2px,color:#14202b
    class inchk,approve,outchk gate
```

Any gate that rejects ends the request with an explicit result. The loop exits only through the budget; when it is spent, the agent finishes with the evidence gathered so far and goes through the output check. Gates are separate layers around the agent, so the injection regression set can be tested without calling an LLM.

## Decisions

- **Split by responsibility, create each package in its week.** Built: `agent/ tools/ retrieval/ llm/ guardrails/ eval/ observability/`. The week 1 API, repository and cache files are still flat in `src/sre_agent/` and were not moved. No empty placeholder directories.
- **One interface and one fake per external dependency** (LLM, tools, embeddings). The vector store is a duck-typed `add` / `search` contract, not a Protocol class. CI needs no network and `eval` reuses the fakes.
- **`AgentRunner` interface.** The week 6 hand-written loop and the week 7 LangGraph version implement the same interface, so the comparison swaps one implementation and leaves tests and eval untouched.
- **Guardrails wrap the agent**, with approval as a node before write-type tool calls.
- **Observability decorates the interfaces.** No Langfuse calls in business code.

## Not doing

- No microservices; single process.
- The incident notes API (week 1 exercise) stays as a storage example and gets no new features.
- No LangGraph before the hand-written loop works, otherwise week 7 has no baseline.
