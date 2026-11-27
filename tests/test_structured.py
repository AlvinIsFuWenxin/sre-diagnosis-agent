import pytest
from pydantic import BaseModel, Field

from sre_agent.llm import FakeLLM, text_response
from sre_agent.llm.structured import StructuredOutputError, generate_structured

ASK = [{"role": "user", "content": "diagnose"}]


class Verdict(BaseModel):
    cause: str
    confidence: float = Field(ge=0, le=1)


def test_valid_json_is_parsed_into_the_model():
    fake = FakeLLM([text_response('{"cause": "oom", "confidence": 0.8}')])

    verdict = generate_structured(fake, ASK, Verdict)

    assert verdict == Verdict(cause="oom", confidence=0.8)
    assert len(fake.calls) == 1


def test_schema_violation_is_fed_back_and_retried_once():
    fake = FakeLLM(
        [
            text_response('{"cause": "oom", "confidence": 7}'),
            text_response('{"cause": "oom", "confidence": 0.7}'),
        ]
    )

    verdict = generate_structured(fake, ASK, Verdict)

    assert verdict.confidence == 0.7
    retry_messages = fake.calls[1]["messages"]
    assert retry_messages[-2]["role"] == "assistant"
    assert retry_messages[-2]["content"][0]["text"] == '{"cause": "oom", "confidence": 7}'
    assert retry_messages[-1]["role"] == "user"
    assert "confidence" in retry_messages[-1]["content"]


def test_non_json_reply_is_retried_too():
    fake = FakeLLM(
        [text_response("sorry, here you go"), text_response('{"cause": "x", "confidence": 0}')]
    )

    assert generate_structured(fake, ASK, Verdict).cause == "x"


def test_gives_up_after_the_retry_budget():
    fake = FakeLLM([text_response("nope"), text_response("still nope")])

    with pytest.raises(StructuredOutputError):
        generate_structured(fake, ASK, Verdict)

    assert len(fake.calls) == 2


def test_the_retry_message_includes_the_json_schema():
    # A small model repeats its mistake if it only hears what failed, not what is expected.
    fake = FakeLLM(
        [
            text_response('{"cause": "oom", "confidence": 7}'),
            text_response('{"cause": "oom", "confidence": 0.7}'),
        ]
    )

    generate_structured(fake, ASK, Verdict)

    feedback = fake.calls[1]["messages"][-1]["content"]
    assert '"maximum": 1' in feedback and '"cause"' in feedback
