import math
import os

import pytest

from sre_agent.config import Settings
from sre_agent.retrieval import EmbeddingError, OllamaEmbedder


class StubPost:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def __call__(self, url, body):
        self.calls.append((url, body))
        return self.reply


def test_embed_posts_model_and_texts_and_returns_the_vectors():
    post = StubPost({"embeddings": [[1.0, 0.0], [0.0, 1.0]]})
    embedder = OllamaEmbedder(model="nomic-embed-text", post=post)

    assert embedder.embed(["a", "b"]) == [[1.0, 0.0], [0.0, 1.0]]
    url, body = post.calls[0]
    assert url == "http://127.0.0.1:11434/api/embed"
    assert body == {"model": "nomic-embed-text", "input": ["a", "b"]}


def test_no_texts_means_no_request():
    post = StubPost({})

    assert OllamaEmbedder(post=post).embed([]) == []
    assert post.calls == []


def test_a_reply_without_embeddings_is_an_error():
    with pytest.raises(EmbeddingError, match="boom"):
        OllamaEmbedder(post=StubPost({"error": "boom"})).embed(["a"])


def test_a_wrong_number_of_vectors_is_an_error():
    with pytest.raises(EmbeddingError, match="expected 2"):
        OllamaEmbedder(post=StubPost({"embeddings": [[1.0]]})).embed(["a", "b"])


@pytest.mark.parametrize("url", ["http://example.com:11434", "http://10.0.0.5:11434"])
def test_only_loopback_hosts_are_allowed(url):
    with pytest.raises(ValueError, match="loopback"):
        OllamaEmbedder(base_url=url)


def test_model_and_dimension_come_from_settings():
    s = Settings()

    assert (s.embedding_model, s.embedding_dim) == ("nomic-embed-text", 768)
    assert s.ollama_url.startswith("http://127.0.0.1")


@pytest.mark.skipif(
    not os.getenv("SRE_AGENT_OLLAMA"), reason="set SRE_AGENT_OLLAMA=1 (needs Ollama)"
)
def test_live_ollama_ranks_the_related_text_first():
    s = Settings()
    embedder = OllamaEmbedder(s.ollama_url, s.embedding_model)

    query, oom, lag = embedder.embed(
        [
            "container killed for exceeding its memory limit",
            "OOMKilled means the container exceeded its memory limit.",
            "Postgres replication lag grows when the replica is overloaded.",
        ]
    )

    def cos(a, b):
        return sum(x * y for x, y in zip(a, b, strict=True)) / (
            math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
        )

    assert len(query) == s.embedding_dim
    assert cos(query, oom) > cos(query, lag)
