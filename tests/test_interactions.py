import json
import threading

from fastapi.testclient import TestClient

from sre_agent.agent import AgentResult, Evidence
from sre_agent.cache import MemoryCache
from sre_agent.config import Settings
from sre_agent.interactions import InteractionLog
from sre_agent.llm import Usage
from sre_agent.main import create_app
from sre_agent.repository import MemoryIncidentRepo


def test_a_record_is_one_json_line_with_the_question_answer_source_and_numbers(tmp_path):
    log = InteractionLog(tmp_path / "i.jsonl")

    iid = log.record(
        mode="ask", topic="sre", session="s1", question="why OOMKilled?", answer="Memory limit.",
        status="answered", source="docs", tools=["search_docs"], steps=2, tokens=900, seconds=7.5,
    )  # fmt: skip

    (row,) = log.interactions()
    assert row["id"] == iid and row["type"] == "interaction" and row["source"] == "docs"
    assert row["tools"] == ["search_docs"] and row["seconds"] == 7.5 and row["ts"]
    assert len((tmp_path / "i.jsonl").read_text().splitlines()) == 1


def test_personal_data_is_redacted_before_it_is_written_and_the_session_is_hashed(tmp_path):
    log = InteractionLog(tmp_path / "i.jsonl")

    log.record(mode="ask", topic="sre", session="secret-session", question="mail bob@example.com",
               answer="ok bob@example.com", status="answered")  # fmt: skip

    text = (tmp_path / "i.jsonl").read_text()
    assert "bob@example.com" not in text and "secret-session" not in text


def test_feedback_is_attached_to_its_interaction_and_the_last_rating_wins(tmp_path):
    log = InteractionLog(tmp_path / "i.jsonl")
    iid = log.record(
        mode="ask", topic="sre", session="s", question="q", answer="a", status="answered"
    )

    assert log.feedback(iid, "down", "wrong namespace")
    assert log.feedback(iid, "up")

    (row,) = log.interactions()
    assert row["rating"] == "up" and row["note"] == ""
    assert not log.feedback("nope", "up")  # unknown id


def test_concurrent_writers_do_not_corrupt_lines(tmp_path):
    log = InteractionLog(tmp_path / "i.jsonl")

    def write():
        for _ in range(25):
            log.record(
                mode="ask",
                topic="sre",
                session="s",
                question="q" * 200,
                answer="a" * 200,
                status="answered",
            )

    threads = [threading.Thread(target=write) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]

    lines = (tmp_path / "i.jsonl").read_text().splitlines()
    assert len(lines) == 200 and all(json.loads(line)["type"] == "interaction" for line in lines)


def test_a_broken_line_is_skipped_when_reading(tmp_path):
    path = tmp_path / "i.jsonl"
    path.write_text('{"type": "interaction", "id": "a", "question": "q"}\nnot json\n')

    assert [r["id"] for r in InteractionLog(path).interactions()] == ["a"]


# --- through the API
class Stub:
    def run(self, question, history=None):
        return AgentResult(
            "hi",
            "answered",
            [Evidence("search_docs", {}, "[a#0] x")],
            2,
            Usage(10, 5),
            source="docs",
        )


def app(tmp_path):
    log = InteractionLog(tmp_path / "i.jsonl")
    api = create_app(
        Settings(agent_table="x"),
        repo=MemoryIncidentRepo(),
        cache=MemoryCache(),
        agent=Stub(),
        interactions=log,
    )
    return TestClient(api), log


def test_ask_records_the_exchange_and_returns_its_id_and_feedback_is_accepted(tmp_path):
    client, log = app(tmp_path)
    with client as c:
        body = c.post("/v1/ask", json={"question": "hello there", "session_id": "abc"}).json()
        res = c.post(
            "/v1/feedback",
            json={"interaction_id": body["interaction_id"], "rating": "down", "note": "slow"},
        )

    assert res.status_code == 200
    (row,) = log.interactions()
    assert row["id"] == body["interaction_id"] and row["question"] == "hello there"
    assert row["source"] == "docs" and row["tools"] == ["search_docs"] and row["tokens"] == 15
    assert row["rating"] == "down" and row["note"] == "slow" and row["seconds"] >= 0


def test_feedback_for_an_unknown_interaction_is_404_and_bad_ratings_are_rejected(tmp_path):
    client, _ = app(tmp_path)
    with client as c:
        assert (
            c.post("/v1/feedback", json={"interaction_id": "zzz", "rating": "up"}).status_code
            == 404
        )
        assert (
            c.post("/v1/feedback", json={"interaction_id": "zzz", "rating": "meh"}).status_code
            == 422
        )


def test_recording_is_off_unless_configured():
    api = create_app(
        Settings(agent_table="x", log_interactions=False),
        repo=MemoryIncidentRepo(),
        cache=MemoryCache(),
        agent=Stub(),
    )
    with TestClient(api) as c:
        body = c.post("/v1/ask", json={"question": "hello there"}).json()

    assert body["interaction_id"] == ""
