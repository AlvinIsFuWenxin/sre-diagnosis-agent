"""Needs `docker compose up -d`. Run: SRE_AGENT_INTEGRATION=1 uv run pytest -m integration"""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from sre_agent.main import create_app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("SRE_AGENT_INTEGRATION"), reason="set SRE_AGENT_INTEGRATION=1"
    ),
]


def test_roundtrip_with_real_postgres_and_redis():
    key = f"it-{uuid.uuid4()}"
    with TestClient(create_app()) as c:
        a = c.post("/v1/incidents", json={"title": "real"}, headers={"Idempotency-Key": key})
        b = c.post("/v1/incidents", json={"title": "real"}, headers={"Idempotency-Key": key})
        assert (a.status_code, b.status_code) == (201, 200)
        assert a.json()["id"] == b.json()["id"]
        assert c.get(f"/v1/incidents/{a.json()['id']}").json()["title"] == "real"
