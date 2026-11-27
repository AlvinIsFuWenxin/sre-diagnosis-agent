# Common tech stack for AI agent engineer roles

Derived from a qualitative reading of several public job postings and skills write-ups. This is a small, non-representative sample, so the tiers below are judgment calls, not statistics.

## Tier A: almost every posting

| Area | What it means |
|---|---|
| Production Python | FastAPI/Flask, asyncio, typing, pytest; microservices, caching, queues, databases |
| LLM API | Message format, streaming, structured output (JSON schema), function/tool calling, prompt caching, token cost |
| Tool calling | Wrapping external APIs as tools, argument validation, retries, idempotency |
| RAG | Chunking, embeddings, vector search, hybrid search (vector + BM25), rerank, query rewriting; debugging poor recall |
| Orchestration | Planning, routing, state, memory, error recovery, step/token/cost limits |
| Evaluation | Golden sets, regression tests, task success, faithfulness, latency, cost; LLM-as-judge; Ragas, DeepEval, LangSmith |
| Guardrails | Input validation, output filtering, PII redaction, prompt-injection defense, human approval for risky actions |
| Observability | Per-run traces; production metrics such as completion rate, latency, token use, hallucination rate |

## Tier B: common

- Orchestration frameworks: LangGraph is named most often; LangChain, LlamaIndex, CrewAI are accepted substitutes. Some postings stress understanding agent architecture rather than only calling a framework.
- Vector stores: pgvector, Milvus, Chroma, FAISS, Qdrant, Elasticsearch.
- Tracing platforms: Langfuse, LangSmith, Braintrust.
- Multi-turn dialogue: session state, context compression, follow-up questions, fallback.
- Cloud and deployment: Docker, Kubernetes, CI/CD, rate limiting, high concurrency.

## Tier C: bonus

- MCP / A2A: building MCP servers, connecting agents to them.
- Guardrail tooling: NeMo Guardrails, Guardrails AI, Llama Guard.
- A/B testing of prompts and models.
- Domain knowledge (finance, trading, support, data analysis), depending on the employer.

Model training and fine-tuning are not a main requirement in these postings and are out of scope here.

## Coverage in this project

| Tier | Covered by |
|---|---|
| A | Whole project: API service, RAG pipeline, agent loop, golden set, guardrails, tracing |
| B | pgvector, LangGraph rewrite, Langfuse, multi-turn tests, Docker and load test |
| C | MCP server, injection regression set, prompt/model A/B report |

## Sources

- https://job-boards.eu.greenhouse.io/binance/jobs/5002667101
- https://careers.sdggroup.com/jobs/8777869-ai-llm-engineer-agentic-orchestration-langgraph
- https://www.att.jobs/job/dallas/principal-ai-agent-engineer-agentic-ai-and-llm-applications/117/103560792336
- https://builtin.com/job/ai-or-ml-engineer-llms-rag-langchain-langgraph/10666722
- https://syrencloud.keka.com/careers/jobdetails/135455
- https://www.mygreatlearning.com/blog/the-complete-ai-agent-engineer-skills-stack-you-need-in-2026/
- https://careerml.com/blog/2026-11-12-ai-agent-engineer-job-postings-skills-employers-list-in-2026/
- https://www.upwork.com/freelance-jobs/apply/Agentic-Engineer-MCP-A2A-RAG-Production-LLM-Systems_~022082036539400908402/
