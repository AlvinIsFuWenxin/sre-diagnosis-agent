import ipaddress
import json
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

Post = Callable[[str, dict[str, Any]], dict[str, Any]]


class EmbeddingError(Exception):
    pass


def _urllib_post(url: str, body: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class OllamaEmbedder:
    """Embeds with a local Ollama server; refuses non-loopback hosts so text never leaves the machine."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "nomic-embed-text",
        post: Post = _urllib_post,
    ) -> None:
        if not _is_loopback(urlparse(base_url).hostname or ""):
            raise ValueError(f"Ollama host must be loopback, got {base_url}")
        self._url, self._model, self._post = f"{base_url.rstrip('/')}/api/embed", model, post

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        reply = self._post(self._url, {"model": self._model, "input": texts})
        vectors = reply.get("embeddings")
        if vectors is None:
            raise EmbeddingError(f"Ollama returned no embeddings: {reply.get('error', reply)}")
        if len(vectors) != len(texts):
            raise EmbeddingError(f"expected {len(texts)} vectors, got {len(vectors)}")
        return vectors
