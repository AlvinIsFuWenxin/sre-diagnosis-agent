import json

from fastapi.testclient import TestClient

from sre_agent.cache import MemoryCache
from sre_agent.config import Settings
from sre_agent.llm import FakeLLM, text_response
from sre_agent.main import create_app
from sre_agent.repository import MemoryIncidentRepo
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    chunk_document,
)
from sre_agent.topics import TopicNotFound
from sre_agent.tutor import Tutor

DOC = Document("probes", "A startup probe checks whether the application has started.")
JUDGEMENT = json.dumps(
    {
        "verdict": "partial",
        "correct_points": ["It checks the app has started"],
        "missing_points": ["It delays the other probes"],
        "misconceptions": [],
        "source_ids": ["probes#0"],
        "follow_up_question": "What happens to the liveness probe meanwhile?",
    }
)


def make_factory(llm):
    chunks = chunk_document(DOC)
    embedder, store = HashEmbedder(), InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = HybridRetriever(embedder, store, BM25Index(chunks))
    return lambda progress: Tutor(llm, retriever, progress)


def app_with(llm, table="chunks_x"):
    def factory(cfg, topic):
        if topic != "sre":
            raise TopicNotFound(topic)
        return make_factory(llm)

    return create_app(
        settings=Settings(agent_table=table),
        repo=MemoryIncidentRepo(),
        cache=MemoryCache(),
        agent=object(),  # not used here
        tutor_factory=factory,
    )


def teach(c, text, session="s1", **extra):
    return c.post("/v1/teach", json={"text": text, "session_id": session, **extra})


def test_naming_a_concept_then_explaining_it_gives_feedback_and_remembers_the_concept():
    llm = FakeLLM([text_response(JUDGEMENT), text_response("yes")])
    app = app_with(llm)
    with TestClient(app) as c:
        first = teach(c, "startup probe").json()
        second = teach(c, "It checks the application has started.").json()

    assert (first["kind"], first["concept"]) == ("ask_explanation", "startup probe")
    assert (second["kind"], second["verdict"]) == ("feedback", "partial")
    assert "It delays the other probes" in second["reply"]
    assert "teach:sre:s1" in app.state.cache.data


def test_progress_is_stored_per_learner_and_outlives_the_session():
    app = app_with(FakeLLM([text_response(JUDGEMENT), text_response("yes")]))
    with TestClient(app) as c:
        teach(c, "startup probe", session="morning", learner="alvin")
        teach(c, "It checks the application has started.", session="morning", learner="alvin")

    saved = json.loads(app.state.cache.data["progress:sre:alvin"])
    assert saved["concepts"]["startup probe"]["last_verdict"] == "partial"


def test_a_new_concept_command_resets_the_session():
    app = app_with(FakeLLM([]))
    with TestClient(app) as c:
        teach(c, "startup probe")
        reset = teach(c, "next concept").json()
        again = teach(c, "init containers").json()

    assert reset["kind"] == "choose_concept" and again["concept"] == "init containers"


def test_the_tutor_is_off_without_an_agent_table():
    with TestClient(app_with(FakeLLM([]), table="")) as c:
        assert teach(c, "startup probe").status_code == 503


def test_an_unknown_topic_is_a_404_and_a_bad_session_id_a_422():
    with TestClient(app_with(FakeLLM([]))) as c:
        assert teach(c, "x", topic="nope").status_code == 404
        assert teach(c, "x", session="bad id!").status_code == 422
