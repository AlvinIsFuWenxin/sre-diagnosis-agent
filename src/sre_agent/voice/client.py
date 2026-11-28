from collections.abc import Callable
from typing import Any

from sre_agent.ollama_http import post_json, require_loopback


class ApiAsk:
    """Asks the local API (/v1/ask); the session id makes the conversation remembered."""

    def __init__(
        self,
        base_url: str,
        session_id: str,
        topic: str | None = None,
        post: Callable[[str, dict[str, Any]], dict[str, Any]] = post_json,
    ) -> None:
        self._url = f"{require_loopback(base_url)}/v1/ask"
        self._session, self._topic, self._post = session_id, topic, post

    def __call__(self, question: str) -> dict[str, Any]:
        body: dict[str, Any] = {"question": question, "session_id": self._session}
        if self._topic:
            body["topic"] = self._topic
        return self._post(self._url, body)


class ApiTeach:
    """The same shape as ApiAsk, but talks to the tutor (/v1/teach) so the voice loop can teach."""

    def __init__(
        self,
        base_url: str,
        session_id: str,
        learner: str | None = None,
        topic: str | None = None,
        post: Callable[[str, dict[str, Any]], dict[str, Any]] = post_json,
    ) -> None:
        self._url = f"{require_loopback(base_url)}/v1/teach"
        self._session, self._learner, self._topic, self._post = session_id, learner, topic, post

    def __call__(self, text: str) -> dict[str, Any]:
        body: dict[str, Any] = {"text": text, "session_id": self._session}
        if self._learner:
            body["learner"] = self._learner
        if self._topic:
            body["topic"] = self._topic
        reply = self._post(self._url, body)
        return {"answer": reply["reply"], "status": reply["kind"]}
