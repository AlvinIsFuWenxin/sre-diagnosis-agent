# Run and verify the whole stack locally

Everything listens on `127.0.0.1` only. Checked on 2026-11-28 (macOS, Docker Desktop, Ollama with `qwen2.5:7b-instruct` and `nomic-embed-text`).

## What runs where

| Service | Address | Started by |
|---|---|---|
| Agent API | http://127.0.0.1:8000 | `uv run --extra langfuse --extra voice uvicorn sre_agent.main:app --host 127.0.0.1 --port 8000` |
| Postgres (pgvector), Redis | ports from `.env` (this machine: 55432, 56379) | `docker compose up -d --wait` |
| Langfuse UI and API | http://127.0.0.1:3000 | `scripts/langfuse_up.sh` |
| kind cluster `sre-agent` | kubeconfig `.kind/kubeconfig`, context `kind-sre-agent` | `scripts/kind_up.sh` |
| Ollama | http://127.0.0.1:11434 | the Ollama app |

Settings live in the git-ignored `.env` (agent table, Langfuse keys, cluster paths) and `.env.langfuse` (Langfuse secrets). `.env.example` lists the names.

## Use it: the chat page

Open **http://127.0.0.1:8000/** (the API root serves a single self-contained page; nothing is loaded from other hosts).

- Type a question and press Enter. Modes: 问答 (`/v1/ask`) and 费曼学习 (`/v1/teach`: name a concept, then explain it in your own words). The topic list comes from `/v1/topics`; switching topic or mode starts a new session; 新会话 starts one on demand. Each answer shows its status, steps, tokens and the tools used.
- 朗读回答: reads answers aloud with the browser's own speech synthesis (local, Chinese or English picked per answer).
- 🎤 voice input: click once to start recording, click again to stop (allow the microphone in the browser's address bar the first time). The recording goes to this machine's `/v1/transcribe` (faster-whisper `small`, needs `uv run --extra voice`; the first request loads the model and takes longer) and the text is sent as your question; nothing goes to a browser vendor's speech service. Choose 中文 or English in the dropdown as the language hint. The command-line loop (`uv run --extra voice python -m sre_agent.voice_cli`, add `--mode teach` for the tutor) does the same without a browser.
- Checked: the page is served (with `Cache-Control: no-store`, because a cached old page hid new features after restarts), its script parses, and the requests it sends return correct answers; `/v1/transcribe` transcribed system-generated Chinese and English speech in the webm/opus format browsers record ("怎么回滚…" came back as "怎么回顾…", a recognition error). Not checked: the microphone itself in a browser, and spoken output.

## Recording and the side reviewer

With `SRE_AGENT_LOG_INTERACTIONS=true` (set in this machine's `.env`) every exchange is appended to `.data/interactions.jsonl` (git-ignored; questions and answers are redacted for personal data, session ids are hashed). Each answer in the chat page has 👍/👎; a 👎 asks for a short note. Turn it off by removing the variable.

The side reviewer reads the log and writes `.data/review-report.md`:

```
uv run python -m sre_agent.review_cli                 # one round
uv run python -m sre_agent.review_cli --watch 300 --limit 5   # keep watching, five exchanges every 5 minutes
```

Open the report to see where answers came from (docs, tools, the model's own knowledge), failures, your ratings and which documentation the judge thinks is missing. Treat the judge's per-answer opinions as leads to check, not as facts; the counts are exact.

## When the Mac gets hot

Stop what you are not using: `pkill -f review_cli` (side reviewer), `docker compose -f docker-compose.langfuse.yml --env-file .env.langfuse stop` (Langfuse, about 3.7 GB and a busy ClickHouse), `docker stop sre-agent-control-plane` (kind), `ollama stop qwen2.5:7b-instruct` (unload a model). At most `SRE_AGENT_MAX_CONCURRENT_REQUESTS` (2) model requests run at once and the context window is `SRE_AGENT_LLM_NUM_CTX` (8192). Everything started again with the commands below; data in the volumes is kept.

## Start, restart, stop

```
docker compose up -d --wait              # Postgres and Redis
./scripts/langfuse_up.sh                 # Langfuse; first run creates .env.langfuse and the tracing keys in .env
./scripts/kind_up.sh                     # cluster and three broken demo pods (first run only)
uv run --extra langfuse uvicorn sre_agent.main:app --host 127.0.0.1 --port 8000
```

Restart the API: stop it (`pkill -f "uvicorn sre_agent.main:app"`) and start it again. After a machine restart, `langfuse_up.sh` is enough for Langfuse (it takes about a minute before the UI answers; ClickHouse is restarted once if its first start loses the port race).

Stop Langfuse without losing data: `docker compose -f docker-compose.langfuse.yml --env-file .env.langfuse stop`. Deleting its data (`down -v`) also deletes the login and every trace.

## Log in to Langfuse

1. Open http://127.0.0.1:3000 (the sign-in page).
2. Email: `local@example.com`.
3. Password: it was generated for you and is stored only in `.env.langfuse`. Copy it without printing it:
   `grep '^LF_USER_PASSWORD=' .env.langfuse | cut -d= -f2 | tr -d '\n' | pbcopy`, then paste into the password field.
4. After signing in open the organisation `sre-agent`, then the project `sre-agent`. The project and its API keys are created on first start from `.env.langfuse`; the same keys are in `.env` as `SRE_AGENT_LANGFUSE_PUBLIC_KEY` and `..._SECRET_KEY`.

Do not use "Sign up": it creates a second, empty organisation without the project and keys.

Verified on 2026-11-28 by posting the same credentials to the sign-in endpoint: the session came back for `local@example.com`. If the password field stays red, you pasted a stale value (the file is rewritten only when it does not exist; deleting it together with the Langfuse volumes creates a new password and new keys).

## Check that it all works

0. **Chat**: open http://127.0.0.1:8000/ and ask `startup probe 什么时候用`.

1. **Health**
   ```
   curl --noproxy '*' -s localhost:8000/healthz
   curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' localhost:3000/api/public/health   # 200
   ```
   `--noproxy '*'` matters on this machine: the shell has a proxy variable and plain `curl` to 127.0.0.1 can time out through it.
2. **Ask a documented question**
   ```
   curl --noproxy '*' -s localhost:8000/v1/ask -H 'Content-Type: application/json' \
     -d '{"question":"When should I use a startup probe?","session_id":"me"}'
   ```
   Expect `"status": "answered"` and a citation like `[concepts/.../probes#1]`.
3. **Ask about the cluster**: `oom-demo 为什么一直重启` (expect OOMKilled and the 32Mi limit), `crash-demo 为什么失败？看看日志` (expect the missing `/etc/app/config.yaml`), `image-demo 为什么起不来？` (expect ImagePullBackOff for `registry.invalid/app:1.0`).
4. **Ask something it cannot know**: `法国的首都是哪里` returns the fixed "I can't find this ... so I won't guess" message with status `no_evidence`.
5. **See the trace**: in Langfuse open Tracing (or Observations) in the `sre-agent` project. A request shows one `agent.run` span with `retrieval.search`, `llm.complete` and `tool.run` children. Only status, step count and token counts are sent, not the question text.
   The same data over the API (the v1 traces endpoint is disabled in Langfuse 4):
   `curl --noproxy '*' -s -u "$PUBLIC:$SECRET" 'localhost:3000/api/public/v2/observations?limit=20'` with the two keys from `.env`.
6. **Everything at once**: `scripts/smoke_local.sh` (about 1 minute) runs its own API on port 8765 and checks compose, Ollama, idempotent create, a documented answer, an injection refusal, sessions in Redis and the tutor.
7. **Tests**: `uv run pytest` (304 pass locally with all optional groups, fewer in CI where those groups are not installed).

## Known behaviour to expect

- Answers come from a 7B local model. On the cluster questions a run sometimes ends with `status: budget_exhausted` (6 steps used without a final answer); on 2026-11-28 this happened on `image-demo` once right after the restart. Ask again, or read the tool evidence in the response. It is a model limit, not a fault in the services.
- A documented question is occasionally answered "can't find" because the relevance gate rejects a weak match (about 21% of answerable questions on the held-out set).
- Voice needs a real microphone and has been checked on generated speech only (`uv run --extra voice python -m sre_agent.voice_cli`).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `curl` to 127.0.0.1 hangs | the shell proxy variable; add `--noproxy '*'` |
| Langfuse health is not 200 right after start | it needs about a minute; check `docker compose -f docker-compose.langfuse.yml --env-file .env.langfuse ps` |
| A Langfuse container is unhealthy with `Connection refused` in its health log | Docker Desktop injected the host proxy; the compose file sets `NO_PROXY`, so only an edited file brings it back |
| `/v1/ask` returns 503 | `SRE_AGENT_AGENT_TABLE` is empty in `.env`, or the table is not ingested (`uv run python -m sre_agent.ingest_cli`) |
| Cluster tools missing from answers | `SRE_AGENT_KUBE_KUBECONFIG` and `SRE_AGENT_KUBE_CONTEXT` are not both set, or the cluster is gone (`./scripts/kind_up.sh`) |
| Pods in `demo` show `ErrImagePull` for busybox | the node cannot pull through the host proxy; `kind_up.sh` loads the image from the host |
| Port 5432 already used | another project owns it; the compose ports come from `SRE_AGENT_PG_PORT` and `SRE_AGENT_REDIS_PORT` |
