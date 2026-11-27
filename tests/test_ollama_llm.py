import os

import pytest

from sre_agent.agent import LoopAgent
from sre_agent.config import Settings
from sre_agent.llm import LLMError, OllamaLLM, Usage
from sre_agent.tools import default_registry

SPECS = [
    {
        "name": "lookup_docs",
        "description": "Look up docs.",
        "input_schema": {"type": "object", "properties": {"topic": {"type": "string"}}},
    }
]


class StubPost:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def __call__(self, url, body):
        self.calls.append((url, body))
        return self.reply


def text_reply(text="hi", done_reason="stop"):
    return {
        "message": {"role": "assistant", "content": text},
        "done_reason": done_reason,
        "prompt_eval_count": 12,
        "eval_count": 5,
    }


def test_request_carries_model_system_messages_tools_and_zero_temperature():
    post = StubPost(text_reply())

    OllamaLLM("qwen2.5:7b-instruct", post=post).complete(
        [{"role": "user", "content": "hello"}], system="be brief", tools=SPECS
    )

    url, body = post.calls[0]
    assert url == "http://127.0.0.1:11434/api/chat"
    assert body["model"] == "qwen2.5:7b-instruct" and body["stream"] is False
    assert body["options"]["temperature"] == 0
    assert body["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hello"},
    ]
    assert body["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "lookup_docs",
                "description": "Look up docs.",
                "parameters": SPECS[0]["input_schema"],
            },
        }
    ]


def test_a_text_reply_becomes_an_llm_response_with_usage():
    reply = OllamaLLM("m", post=StubPost(text_reply("hello there"))).complete(
        [{"role": "user", "content": "x"}]
    )

    assert (reply.text, reply.stop_reason, reply.usage) == ("hello there", "end_turn", Usage(12, 5))


def test_tool_calls_become_tool_use_blocks_and_missing_ids_are_generated():
    raw = {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_a",
                    "function": {"name": "lookup_docs", "arguments": {"topic": "oom"}},
                },
                {"function": {"name": "query_metrics", "arguments": {"service": "api"}}},
            ],
        },
        "done_reason": "stop",
        "prompt_eval_count": 1,
        "eval_count": 1,
    }

    reply = OllamaLLM("m", post=StubPost(raw)).complete([{"role": "user", "content": "x"}])

    assert reply.stop_reason == "tool_use"
    first, second = reply.tool_calls
    assert (first.id, first.name, first.input) == ("call_a", "lookup_docs", {"topic": "oom"})
    assert second.id and second.id != first.id and second.name == "query_metrics"


def test_length_cutoff_is_reported_as_max_tokens():
    reply = OllamaLLM("m", post=StubPost(text_reply("cut", "length"))).complete(
        [{"role": "user", "content": "x"}]
    )

    assert reply.stop_reason == "max_tokens"


def test_a_tool_round_trip_is_translated_to_ollama_messages():
    post = StubPost(text_reply())
    history = [
        {"role": "user", "content": "what is oom?"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "Let me look."},
                {"type": "tool_use", "id": "t1", "name": "lookup_docs", "input": {"topic": "oom"}},
            ],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "memory limit"}],
        },
    ]

    OllamaLLM("m", post=post).complete(history)

    sent = post.calls[0][1]["messages"]
    assert sent[1] == {
        "role": "assistant",
        "content": "Let me look.",
        "tool_calls": [
            {"id": "t1", "function": {"name": "lookup_docs", "arguments": {"topic": "oom"}}}
        ],
    }
    assert sent[2] == {"role": "tool", "tool_name": "lookup_docs", "content": "memory limit"}


def test_an_error_reply_raises():
    with pytest.raises(LLMError, match="model not found"):
        OllamaLLM("m", post=StubPost({"error": "model not found"})).complete(
            [{"role": "user", "content": "x"}]
        )


def test_only_loopback_hosts_are_allowed():
    with pytest.raises(ValueError, match="loopback"):
        OllamaLLM("m", base_url="http://example.com:11434")


def test_model_comes_from_settings():
    assert Settings().llm_model == "qwen2.5:7b-instruct"


live = pytest.mark.skipif(
    not os.getenv("SRE_AGENT_OLLAMA"), reason="set SRE_AGENT_OLLAMA=1 (needs Ollama and the model)"
)


@live
def test_live_model_calls_a_tool_then_answers_from_its_result():
    s = Settings()
    agent = LoopAgent(OllamaLLM(s.llm_model, s.ollama_url), default_registry())

    result = agent.run("What does OOMKilled mean? Use the lookup_docs tool to check.")

    assert result.status == "answered"
    assert [e.tool for e in result.evidence if not e.is_error][:1] == ["lookup_docs"]
    assert "memory" in result.answer.lower()
    assert result.usage.input_tokens > 0 and result.usage.output_tokens > 0


@live
def test_live_model_repairs_its_own_schema_violation_after_feedback():
    from pydantic import BaseModel, Field

    from sre_agent.llm import LoggedLLM, UsageLog
    from sre_agent.llm.structured import generate_structured

    class Verdict(BaseModel):
        cause: str
        confidence: float = Field(ge=0, le=1)

    log = UsageLog()
    llm = LoggedLLM(OllamaLLM(Settings().llm_model, Settings().ollama_url), log)
    # Asking for a percentage conflicts with the 0..1 schema, forcing a validation error first.
    ask = [
        {
            "role": "user",
            "content": "A pod restarts every few minutes with reason OOMKilled. Reply with JSON "
            "only, keys: cause (string), confidence (a percentage from 0 to 100).",
        }
    ]

    verdict = generate_structured(llm, ask, Verdict)

    assert 0 <= verdict.confidence <= 1
    assert len(log.entries) == 2  # first reply violated the schema, the second fixed it
