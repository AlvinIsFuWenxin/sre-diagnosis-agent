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


def test_memory_state_survives_a_round_trip_including_the_summary():
    llm = FakeLLM([text_response("earlier: turn 0 and 1")])
    memory = ConversationMemory(llm, summarize_after=2, keep_last=1)
    fill(memory, 3)  # the third turn triggers a summary of the first two

    restored = ConversationMemory.from_state(llm, memory.to_state(), summarize_after=2, keep_last=1)

    assert restored.messages() == memory.messages()
    assert "earlier: turn 0 and 1" in restored.messages()[0]["content"]


def test_a_missing_state_gives_an_empty_memory():
    assert ConversationMemory.from_state(FakeLLM([]), None).messages() == []
