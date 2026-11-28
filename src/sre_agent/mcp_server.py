"""MCP server (stdio) that exposes the document search to other agents and editors.

    uv run --extra mcp python -m sre_agent.mcp_server

Two read-only tools: search_docs and list_topics. The search is the same one the agent uses,
so the relevance gate and the honest "no results" apply. Needs the compose Postgres and Ollama
(for embeddings) running; add it to a client, for example Claude Code:
    claude mcp add sre-docs -- uv run --directory <this repo> --extra mcp python -m sre_agent.mcp_server
"""

from collections.abc import Callable

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from sre_agent.config import Settings
from sre_agent.retrieval import HybridRetriever
from sre_agent.tools import search_docs_tool
from sre_agent.topics import TopicNotFound, list_topics, load_topic

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)


def make_server(cfg: Settings, retriever_for: Callable[[str], HybridRetriever]) -> MCPServer:
    server = MCPServer(
        "sre-docs",
        instructions=(
            "Search a local, curated documentation index (Kubernetes debugging and Pod "
            "configuration, Prometheus). Results are chunks prefixed with a citable [id#n]; "
            "'no results' means the index has nothing relevant, so do not guess."
        ),
    )

    @server.tool(annotations=READ_ONLY)
    def search_docs(query: str, k: int = 3, topic: str | None = None) -> str:
        """Search the documentation index; returns chunks, each starting with a citable [id#n]."""
        name = topic or cfg.topic
        try:
            retriever = retriever_for(name)
        except TopicNotFound:
            raise ValueError(f"unknown topic: {name}") from None
        tool = search_docs_tool(retriever)
        return tool.func(tool.args_model(query=query, k=k))  # validates the length and k

    @server.tool(name="list_topics", annotations=READ_ONLY)
    def topics_tool() -> dict[str, str]:
        """The topics that can be searched, name to title."""
        return list_topics()

    return server


def main() -> None:
    from sre_agent.wiring import build_retriever

    cfg = Settings()
    cache: dict[str, HybridRetriever] = {}

    def retriever_for(name: str) -> HybridRetriever:
        if name not in cache:
            cache[name] = build_retriever(cfg, load_topic(name))
        return cache[name]

    make_server(cfg, retriever_for).run("stdio")


if __name__ == "__main__":
    main()
