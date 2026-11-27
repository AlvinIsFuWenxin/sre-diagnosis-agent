from sre_agent.ollama_http import Post, post_json, require_loopback


class EmbeddingError(Exception):
    pass


class OllamaEmbedder:
    """Embeds with a local Ollama server; refuses non-loopback hosts so text never leaves the machine."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "nomic-embed-text",
        post: Post = post_json,
    ) -> None:
        self._url, self._model, self._post = f"{require_loopback(base_url)}/api/embed", model, post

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
