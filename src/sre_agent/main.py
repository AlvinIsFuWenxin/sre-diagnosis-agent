import asyncio
import hashlib
import json
import tempfile
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from psycopg_pool import AsyncConnectionPool
from redis.asyncio import Redis
from starlette.concurrency import run_in_threadpool

from .agent import AgentRunner, ConversationMemory
from .cache import Cache, RedisCache
from .config import Settings
from .guardrails.checks import redact_pii
from .interactions import InteractionLog
from .llm import LLMClient
from .models import (
    AskIn,
    AskOut,
    EvidenceOut,
    FeedbackIn,
    Incident,
    IncidentIn,
    TeachIn,
    TeachOut,
    UsageOut,
)
from .repository import IncidentRepo, PgIncidentRepo
from .sessions import SessionStore
from .topics import TopicNotFound, list_topics
from .tutor import ProgressStore, Tutor
from .wiring import build_agent, build_tutor_factory, local_llm

PENDING = "pending"


CHAT_PAGE = Path(__file__).parent / "static" / "chat.html"
MAX_AUDIO_BYTES = 10 * 1024 * 1024


def _default_stt() -> Callable[[Path, str | None], str]:
    """One lazily loaded faster-whisper model shared by all requests (voice extra, local)."""
    holder: dict[str, object] = {}

    def run(path: Path, language: str | None) -> str:
        if "stt" not in holder:
            from .voice import FasterWhisperSTT

            holder["stt"] = FasterWhisperSTT()
        return holder["stt"].transcribe(path, language)  # type: ignore[attr-defined]

    return run


def create_app(
    settings: Settings | None = None,
    repo: IncidentRepo | None = None,
    cache: Cache | None = None,
    agent: AgentRunner | None = None,
    agent_factory: Callable[[Settings, str], AgentRunner] = build_agent,
    memory_llm: LLMClient | None = None,
    tutor_factory: Callable[
        [Settings, str], Callable[[ProgressStore], Tutor]
    ] = build_tutor_factory,
    interactions: InteractionLog | None = None,
    stt: Callable[[Path, str | None], str] | None = None,
) -> FastAPI:
    """Pass repo/cache to inject fakes; otherwise real Postgres/Redis are opened at startup.

    /v1/ask needs an agent: pass one (it serves the default topic), or set SRE_AGENT_AGENT_TABLE so
    agents are built from topics/<name>.toml, the default topic at startup and others on first use.
    """
    cfg = settings or Settings()
    # One local model serves everything: more than a few at once only adds heat and memory.
    slots = asyncio.Semaphore(cfg.max_concurrent_requests)
    log = interactions or (
        InteractionLog(Path(cfg.log_dir) / "interactions.jsonl") if cfg.log_interactions else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = redis = None
        if repo is None:
            pool = AsyncConnectionPool(cfg.database_url, min_size=1, max_size=5, open=False)
            await pool.open()
            pg_repo = PgIncidentRepo(pool)
            await pg_repo.init_schema()
            app.state.repo = pg_repo
        else:
            app.state.repo = repo
        if cache is None:
            redis = Redis.from_url(cfg.redis_url, decode_responses=True)
            app.state.cache = RedisCache(redis)
        else:
            app.state.cache = cache
        app.state.agents = {}
        if agent is not None:
            app.state.agents[cfg.topic] = agent
        elif cfg.agent_table:
            app.state.agents[cfg.topic] = agent_factory(cfg, cfg.topic)
        app.state.sessions = SessionStore(app.state.cache, cfg.session_ttl_seconds)
        app.state.teach_sessions = SessionStore(app.state.cache, cfg.session_ttl_seconds, "teach")
        app.state.progress = SessionStore(app.state.cache, 365 * 86400, "progress")  # a year
        app.state.tutors = {}
        app.state.stt = _default_stt()
        app.state.memory_llm = memory_llm or local_llm(cfg)
        yield
        if pool:
            await pool.close()
        if redis:
            await redis.aclose()

    app = FastAPI(title="sre-diagnosis-agent", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def chat_page() -> HTMLResponse:
        # no-store: a stale cached page hid new features after a restart
        return HTMLResponse(
            CHAT_PAGE.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"}
        )

    @app.post("/v1/transcribe")
    async def transcribe(
        request: Request, lang: str | None = Query(default=None, pattern=r"^(zh|en)$")
    ) -> dict[str, str]:
        """Local speech to text for the chat page: audio in, text out; nothing leaves this machine."""
        data = await request.body()
        if not data:
            raise HTTPException(400, "empty audio")
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "audio too large")
        run = stt or request.app.state.stt

        def work() -> str:
            with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as f:
                f.write(data)
            path = Path(f.name)
            try:
                return run(path, lang)
            finally:
                path.unlink(missing_ok=True)

        try:
            async with slots:
                return {"text": await run_in_threadpool(work)}
        except ImportError:
            raise HTTPException(503, "speech library missing: uv sync --extra voice") from None
        except Exception as err:  # noqa: BLE001 - any decoder or model failure is reported as a 500
            raise HTTPException(500, f"transcription failed: {err}") from None

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/teach", response_model=TeachOut)
    async def teach(body: TeachIn, request: Request) -> TeachOut:
        topic = body.topic or cfg.topic
        if not cfg.agent_table:
            raise HTTPException(503, "LLM not configured")
        make = request.app.state.tutors.get(topic)
        if make is None:
            try:
                make = await run_in_threadpool(tutor_factory, cfg, topic)
            except TopicNotFound:
                raise HTTPException(404, f"unknown topic: {topic}") from None
            request.app.state.tutors[topic] = make
        learner = body.learner or body.session_id
        teach_sessions, progress = request.app.state.teach_sessions, request.app.state.progress
        state = await teach_sessions.load(f"{topic}:{body.session_id}") or {}
        saved = await progress.load(f"{topic}:{learner}")

        started = time.perf_counter()

        def work():  # blocking: retrieval and the judging model call
            store = ProgressStore.from_state(saved) if saved else ProgressStore()
            new_state, reply = make(store).turn(state, learner, body.text)
            return new_state, reply, store.to_state(learner)

        async with slots:
            new_state, reply, new_progress = await run_in_threadpool(work)
        await teach_sessions.save(f"{topic}:{body.session_id}", new_state)
        await progress.save(f"{topic}:{learner}", new_progress)
        iid = (
            log.record(
                mode="teach",
                topic=topic,
                session=body.session_id,
                question=body.text,
                answer=reply.text,
                status=reply.kind,
                seconds=time.perf_counter() - started,
                extra={"verdict": reply.verdict, "concept": new_state.get("concept")},
            )
            if log
            else ""
        )
        return TeachOut(
            reply=reply.text,
            kind=reply.kind,
            verdict=reply.verdict,
            concept=new_state.get("concept"),
            interaction_id=iid,
        )

    @app.get("/v1/topics")
    def topics() -> dict[str, str]:
        return list_topics()

    @app.post("/v1/ask", response_model=AskOut)
    async def ask(body: AskIn, request: Request) -> AskOut:
        topic = body.topic or cfg.topic
        agents = request.app.state.agents
        runner = agents.get(topic)
        if runner is None:
            if not cfg.agent_table:
                raise HTTPException(503, "LLM not configured")
            try:  # building reads the table and may take a moment, so off the event loop
                runner = await run_in_threadpool(agent_factory, cfg, topic)
            except TopicNotFound:
                raise HTTPException(404, f"unknown topic: {topic}") from None
            agents[topic] = runner
        sid, sessions = body.session_id, request.app.state.sessions
        skey = f"{topic}:{sid}" if sid else None
        state = await sessions.load(skey) if skey else None

        def work():  # blocking: the model calls (answer, and a summary when the session is long)
            memory = (
                ConversationMemory.from_state(
                    request.app.state.memory_llm,
                    state,
                    cfg.memory_summarize_after,
                    cfg.memory_keep_last,
                )
                if sid
                else None
            )
            result = runner.run(body.question, memory.messages() if memory else None)
            # Only successful exchanges are remembered, and the question goes in redacted.
            if memory and result.status == "answered":
                memory.add("user", redact_pii(body.question).text)
                memory.add("assistant", result.answer)
            return result, (memory.to_state() if memory else None)

        started = time.perf_counter()
        async with slots:
            r, new_state = await run_in_threadpool(work)
        if skey and new_state is not None:
            await sessions.save(skey, new_state)
        iid = (
            log.record(
                mode="ask",
                topic=topic,
                session=sid,
                question=body.question,
                answer=r.answer,
                status=r.status,
                source=r.source,
                tools=[e.tool for e in r.evidence if not e.is_error],
                steps=r.steps,
                tokens=r.usage.input_tokens + r.usage.output_tokens,
                seconds=time.perf_counter() - started,
            )
            if log
            else ""
        )
        return AskOut(
            answer=r.answer,
            status=r.status,
            steps=r.steps,
            evidence=[EvidenceOut(tool=e.tool, is_error=e.is_error) for e in r.evidence],
            usage=UsageOut(input_tokens=r.usage.input_tokens, output_tokens=r.usage.output_tokens),
            source=r.source,
            interaction_id=iid,
        )

    @app.post("/v1/feedback")
    def feedback(body: FeedbackIn) -> dict[str, str]:
        if log is None:
            raise HTTPException(503, "recording is off (set SRE_AGENT_LOG_INTERACTIONS=true)")
        if not log.feedback(body.interaction_id, body.rating, body.note):
            raise HTTPException(404, "unknown interaction")
        return {"status": "recorded"}

    @app.post("/v1/incidents", response_model=Incident, status_code=201)
    async def create_incident(
        body: IncidentIn,
        request: Request,
        response: Response,
        idempotency_key: str | None = Header(default=None, max_length=200),
    ) -> Incident:
        r, c = request.app.state.repo, request.app.state.cache
        if not idempotency_key:
            return await r.create(body.title, body.description)

        key = f"idem:{idempotency_key}"
        digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        claimed = await c.set_if_absent(
            key, json.dumps({"hash": digest, "state": PENDING}), cfg.idempotency_ttl_seconds
        )
        if not claimed:
            stored = json.loads(await c.get(key) or "{}")
            if stored.get("hash") != digest:
                raise HTTPException(422, "Idempotency-Key reused with a different body")
            if stored.get("state") == PENDING:
                raise HTTPException(409, "A request with this Idempotency-Key is in progress")
            response.status_code = 200
            return Incident.model_validate(stored["incident"])
        try:
            inc = await r.create(body.title, body.description)
        except Exception:
            await c.delete(key)  # let the client retry
            raise
        await c.set(
            key,
            json.dumps({"hash": digest, "state": "done", "incident": inc.model_dump(mode="json")}),
            cfg.idempotency_ttl_seconds,
        )
        return inc

    @app.get("/v1/incidents/{incident_id}", response_model=Incident)
    async def get_incident(incident_id: int, request: Request) -> Incident:
        r, c = request.app.state.repo, request.app.state.cache
        key = f"incident:{incident_id}"
        if hit := await c.get(key):
            return Incident.model_validate_json(hit)
        inc = await r.get(incident_id)
        if inc is None:
            raise HTTPException(404, "incident not found")
        await c.set(key, inc.model_dump_json(), cfg.cache_ttl_seconds)
        return inc

    return app


app = create_app()
