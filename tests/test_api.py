import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from sre_agent.cache import MemoryCache
from sre_agent.main import create_app
from sre_agent.models import IncidentIn
from sre_agent.repository import MemoryIncidentRepo


@pytest.fixture
def parts():
    return MemoryIncidentRepo(), MemoryCache()


@pytest.fixture
def client(parts):
    repo, cache = parts
    with TestClient(create_app(repo=repo, cache=cache)) as c:
        yield c


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_create_and_get(client):
    created = client.post("/v1/incidents", json={"title": "disk full", "description": "node-3"})
    assert created.status_code == 201
    got = client.get(f"/v1/incidents/{created.json()['id']}")
    assert got.status_code == 200
    assert got.json()["title"] == "disk full"


def test_get_missing_is_404(client):
    assert client.get("/v1/incidents/999").status_code == 404


@pytest.mark.parametrize("body", [{"title": ""}, {}, {"title": "x" * 201}])
def test_validation_rejects_bad_body(client, body):
    assert client.post("/v1/incidents", json=body).status_code == 422


def test_second_get_is_served_from_cache(client, parts):
    repo, _ = parts
    iid = client.post("/v1/incidents", json={"title": "oom"}).json()["id"]
    client.get(f"/v1/incidents/{iid}")
    client.get(f"/v1/incidents/{iid}")
    assert repo.get_calls == 1


def test_idempotent_retry_returns_same_incident(client, parts):
    repo, _ = parts
    h = {"Idempotency-Key": "k1"}
    first = client.post("/v1/incidents", json={"title": "a"}, headers=h)
    second = client.post("/v1/incidents", json={"title": "a"}, headers=h)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert repo.create_calls == 1


def test_idempotency_key_reuse_with_other_body_is_422(client):
    h = {"Idempotency-Key": "k2"}
    client.post("/v1/incidents", json={"title": "a"}, headers=h)
    assert client.post("/v1/incidents", json={"title": "b"}, headers=h).status_code == 422


def test_in_flight_duplicate_is_409(client, parts):
    _, cache = parts
    digest = hashlib.sha256(IncidentIn(title="a").model_dump_json().encode()).hexdigest()
    cache.data["idem:k3"] = json.dumps({"hash": digest, "state": "pending"})
    r = client.post("/v1/incidents", json={"title": "a"}, headers={"Idempotency-Key": "k3"})
    assert r.status_code == 409


def test_failed_create_releases_key(parts):
    repo, cache = parts

    async def boom(*_):
        raise RuntimeError("db down")

    repo.create = boom
    with TestClient(create_app(repo=repo, cache=cache), raise_server_exceptions=False) as c:
        r = c.post("/v1/incidents", json={"title": "a"}, headers={"Idempotency-Key": "k4"})
    assert r.status_code == 500
    assert "idem:k4" not in cache.data


def test_llm_bound_requests_never_run_more_than_the_configured_number_at_once():
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from sre_agent.agent import AgentResult
    from sre_agent.config import Settings

    state = {"now": 0, "peak": 0}
    lock = threading.Lock()

    class Slow:
        def run(self, question, history=None):
            with lock:
                state["now"] += 1
                state["peak"] = max(state["peak"], state["now"])
            time.sleep(0.15)
            with lock:
                state["now"] -= 1
            return AgentResult("ok", "answered")

    api = create_app(
        Settings(agent_table="x", max_concurrent_requests=2),
        repo=MemoryIncidentRepo(),
        cache=MemoryCache(),
        agent=Slow(),
    )
    with TestClient(api) as c, ThreadPoolExecutor(8) as pool:
        codes = list(
            pool.map(
                lambda _: c.post("/v1/ask", json={"question": "hello there"}).status_code, range(8)
            )
        )

    assert codes == [200] * 8 and state["peak"] == 2
