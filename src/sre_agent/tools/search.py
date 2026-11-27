from pydantic import BaseModel, Field

from sre_agent.tools.registry import Tool

NO_RESULTS = "no results"  # what search_docs returns when nothing relevant was found


class SearchDocsArgs(BaseModel):
    query: str = Field(min_length=1, description="Keywords describing the problem")
    k: int = Field(default=3, ge=1, le=10, description="How many chunks to return")


def search_docs_tool(retriever) -> Tool:
    """Expose a retriever as a tool; each line starts with [doc#index] so answers can cite it."""

    def run(args: SearchDocsArgs) -> str:
        hits = retriever.search(args.query, k=args.k)
        return "\n".join(f"[{h.chunk.id}] {h.chunk.text}" for h in hits) or NO_RESULTS

    return Tool(
        "search_docs",
        "Search the runbook index; returns chunks prefixed with a citable [doc#index].",
        SearchDocsArgs,
        run,
    )
