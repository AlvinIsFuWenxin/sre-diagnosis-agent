import re

from fastapi.testclient import TestClient

from sre_agent.cache import MemoryCache
from sre_agent.config import Settings
from sre_agent.main import create_app
from sre_agent.repository import MemoryIncidentRepo


def client():
    app = create_app(Settings(), repo=MemoryIncidentRepo(), cache=MemoryCache())
    return TestClient(app)


def test_the_root_serves_the_chat_page():
    res = client().get("/")

    assert res.status_code == 200 and res.headers["content-type"].startswith("text/html")
    html = res.text
    for needle in (
        "/v1/ask",
        "/v1/teach",
        "/v1/topics",
        "speechSynthesis",
        "MediaRecorder",
        "/v1/transcribe",
    ):
        assert needle in html, needle


def test_the_page_loads_nothing_from_other_hosts():
    html = client().get("/").text

    external = re.findall(r"""(?:src|href)=["']https?://""", html)
    assert external == [] and "fetch('http" not in html and 'fetch("http' not in html


def test_the_page_does_not_pull_the_questions_into_html_unescaped():
    html = client().get("/").text

    assert "innerHTML" not in html  # answers are model output: only textContent


def test_the_feynman_mode_prefers_the_agent_topic_and_says_what_each_mode_is_for():
    html = client().get("/").text

    assert "'agent'" in html  # picks the self-teaching topic when switching to the Feynman mode
    assert "介绍" in html and "评判" in html


def test_the_page_shows_where_each_answer_came_from():
    html = client().get("/").text

    assert "j.source" in html and "模型直答" in html and "资料" in html and "工具" in html


def test_each_answer_gets_rating_buttons_that_post_feedback_for_its_interaction():
    html = client().get("/").text

    assert "/v1/feedback" in html and "interaction_id" in html and "👍" in html and "👎" in html


def test_the_page_is_never_cached_so_a_new_version_shows_after_a_restart():
    assert "no-store" in client().get("/").headers["cache-control"]


def test_voice_input_records_in_the_browser_and_is_transcribed_locally_not_by_a_vendor_service():
    html = client().get("/").text

    assert "getUserMedia" in html and "/v1/transcribe" in html
    assert "SpeechRecognition" not in html and "webkitSpeechRecognition" not in html
