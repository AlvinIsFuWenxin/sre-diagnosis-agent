import uuid
from typing import Any

from sre_agent.llm.base import LLMError, LLMResponse, Message, Usage
from sre_agent.ollama_http import Post, post_json, require_loopback


def _to_ollama(messages: list[Message], system: str | None) -> list[dict[str, Any]]:
    """Translate Anthropic-shaped messages (text, tool_use, tool_result blocks) to Ollama's."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
    tool_names: dict[str, str] = {}  # tool_use id -> name; Ollama's tool message wants the name
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
        elif m["role"] == "assistant":
            calls = []
            for b in content:
                if b["type"] == "tool_use":
                    tool_names[b["id"]] = b["name"]
                    calls.append(
                        {"id": b["id"], "function": {"name": b["name"], "arguments": b["input"]}}
                    )
            msg: dict[str, Any] = {
                "role": "assistant",
                "content": "".join(b["text"] for b in content if b["type"] == "text"),
            }
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
        else:
            for b in content:
                if b["type"] == "tool_result":
                    name = tool_names.get(b["tool_use_id"], "")
                    out.append({"role": "tool", "tool_name": name, "content": b["content"]})
                elif b["type"] == "text":
                    out.append({"role": "user", "content": b["text"]})
    return out


class OllamaLLM:
    """LLMClient on a local Ollama server (loopback only), so no paid API is involved."""

    def __init__(
        self,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        post: Post = post_json,
        options: dict[str, Any] | None = None,
    ) -> None:
        self._model, self._post = model, post
        self._url = f"{require_loopback(base_url)}/api/chat"
        self._options = {"temperature": 0, **(options or {})}

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self._model,
            "stream": False,
            "messages": _to_ollama(messages, system),
            "options": self._options,
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools
            ]
        raw = self._post(self._url, body)
        msg = raw.get("message")
        if msg is None:
            raise LLMError(f"Ollama returned no message: {raw.get('error', raw)}")

        content: list[dict[str, Any]] = []
        if msg.get("content"):
            content.append({"type": "text", "text": msg["content"]})
        for call in msg.get("tool_calls") or []:
            fn = call["function"]
            content.append(
                {
                    "type": "tool_use",
                    "id": call.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                    "name": fn["name"],
                    "input": fn["arguments"],
                }
            )
        has_tools = any(b["type"] == "tool_use" for b in content)
        stop = (
            "tool_use"
            if has_tools
            else "max_tokens"
            if raw.get("done_reason") == "length"
            else "end_turn"
        )
        usage = Usage(raw.get("prompt_eval_count", 0), raw.get("eval_count", 0))
        return LLMResponse(content, usage, stop)
