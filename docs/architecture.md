# Architecture

Target architecture and the request path. Status marks what exists today; everything else is planned for the week shown. Update the status when a module lands. The authoritative status table is in [progress.md](progress.md). An interactive version of the same diagrams: [assets/architecture.html](assets/architecture.html) (open in a browser).

## Layers

Green = exists with a real backend (week 1). Blue = built and tested, but on fakes or in-memory backends. Dashed = not started. Purple outline = validation or approval gate.

```mermaid
flowchart TB
    client(["Client - curl or UI"])
    api["api - FastAPI<br/>/v1/ask /v1/incidents"]
    guard{{"guardrails - W11<br/>in - injection, PII<br/>out - citations, write approval"}}
    agent["agent - W6 to W7<br/>AgentRunner - hand-written loop or LangGraph<br/>step and token budget"]
    llm["llm - W2<br/>thin client, usage log"]
    retr["retrieval - W3 to W5<br/>chunk, hybrid search, RRF"]
    tools["tools - W2 and W6<br/>pydantic-validated, read-only"]
    mcp["mcp_server - W11<br/>exposes search_docs"]
    mcpc(["MCP client"])
    evalm["eval - W5 and W9<br/>golden set replay, offline"]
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
    mcpc -->|"MCP"| mcp
    mcp -->|"shared registry"| tools
    tools -->|"kubectl read-only"| kind
    retr -->|"pgvector"| pg
    llm -->|"response cache"| redis
    api -->|"idempotency, rate limit"| redis
    evalm -.->|"same AgentRunner interface"| agent

    classDef done fill:#d9f1ed,stroke:#0f766e,stroke-width:2px,color:#14202b
    classDef built fill:#dbe8f7,stroke:#2563a8,stroke-width:2px,color:#14202b
    classDef plan fill:#ffffff,stroke:#55677a,stroke-dasharray:5 4,color:#14202b
    classDef gate fill:#ece7fa,stroke:#6d4fc2,stroke-width:2px,color:#14202b
    class api,redis,pg done
    class agent,llm,retr,tools,evalm,obs built
    class mcp,mcpc,kind,client plan
    class guard gate
```

Built today (blue): `llm` has the interface, a fake, a usage log and a real local adapter (`OllamaLLM`, loopback only), but no Anthropic adapter; `retrieval` defaults to in-memory with a hash embedder, but `PgVectorStore` and the local `OllamaEmbedder` exist and are tested against the real services (no ingestion pipeline or real corpus yet); `tools` are mock data except `search_docs`, which wraps whichever retriever it is given; `observability` has an in-memory tracer, no Langfuse export; `guardrails` are regex heuristics. `POST /v1/ask` exists but returns 503 until an agent is wired in, which needs a real LLM adapter. `agent` also has a conversation memory that is not connected to the API. `mcp_server` and `kind` have no code.

Dependencies point down only: `api` knows `guardrails`; `agent` knows the three interfaces `llm`, `retrieval`, `tools`. There is one tool registry; the MCP server is a second way out of it. `eval` replays the golden set through the same `AgentRunner` interface and is not in the request path.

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

- **Split by responsibility, create each package in its week.** Today `src/sre_agent/` is flat. Target packages: `api/ agent/ tools/ retrieval/ llm/ guardrails/ eval/`. No empty placeholder directories.
- **One Protocol and one in-memory fake per external dependency** (LLM, kubectl, embeddings). CI needs no network and `eval` reuses the fakes.
- **`AgentRunner` interface.** The week 6 hand-written loop and the week 7 LangGraph version implement the same interface, so the comparison swaps one implementation and leaves tests and eval untouched.
- **Guardrails wrap the agent**, with approval as a node before write-type tool calls.
- **Observability decorates the interfaces.** No Langfuse calls in business code.

## Not doing

- No microservices; single process.
- The incident notes API (week 1 exercise) stays as a storage example and gets no new features.
- No LangGraph before the hand-written loop works, otherwise week 7 has no baseline.
