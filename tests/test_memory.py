from sre_agent.agent import ConversationMemory
from sre_agent.llm import FakeLLM, text_response


def fill(memory: ConversationMemory, n: int) -> None:
    for i in range(n):
        memory.add("user" if i % 2 == 0 else "assistant", f"turn {i}")


def test_short_conversations_are_kept_verbatim_without_calling_the_llm():
    llm = FakeLLM([])
    memory = ConversationMemory(llm, summarize_after=6, keep_last=2)

    fill(memory, 4)

    assert [m["content"] for m in memory.messages()] == ["turn 0", "turn 1", "turn 2", "turn 3"]
    assert llm.calls == []


def test_old_turns_are_summarised_and_recent_ones_stay_verbatim():
    llm = FakeLLM([text_response("User asked about turn 0..3.")])
    memory = ConversationMemory(llm, summarize_after=4, keep_last=2)

    fill(memory, 5)

    messages = memory.messages()
    assert "User asked about turn 0..3." in messages[0]["content"]
    assert messages[0]["role"] == "user"
    assert [m["content"] for m in messages[1:]] == ["turn 3", "turn 4"]
    prompt = llm.calls[0]["messages"][0]["content"]
    assert "turn 0" in prompt and "turn 2" in prompt and "turn 4" not in prompt


def test_a_second_summary_builds_on_the_first():
    llm = FakeLLM([text_response("first summary"), text_response("second summary")])
    memory = ConversationMemory(llm, summarize_after=4, keep_last=2)

    fill(memory, 9)

    assert "first summary" in llm.calls[1]["messages"][0]["content"]
    assert "second summary" in memory.messages()[0]["content"]
    assert len(llm.calls) == 2
