from typing import Any

from sre_agent.llm import LLMClient, Message


class ConversationMemory:
    """Keeps recent turns verbatim and folds older ones into a running LLM-written summary."""

    def __init__(self, llm: LLMClient, summarize_after: int = 10, keep_last: int = 4) -> None:
        self._llm, self._summarize_after, self._keep_last = llm, summarize_after, keep_last
        self._turns: list[Message] = []
        self._summary = ""

    @classmethod
    def from_state(
        cls,
        llm: LLMClient,
        state: dict[str, Any] | None,
        summarize_after: int = 10,
        keep_last: int = 4,
    ) -> "ConversationMemory":
        memory = cls(llm, summarize_after, keep_last)
        if state:
            memory._summary = state.get("summary", "")
            memory._turns = [dict(t) for t in state.get("turns", [])]
        return memory

    def to_state(self) -> dict[str, Any]:
        return {"summary": self._summary, "turns": [dict(t) for t in self._turns]}

    def add(self, role: str, content: str) -> None:
        self._turns.append({"role": role, "content": content})
        if len(self._turns) > self._summarize_after:
            self._compact()

    def messages(self) -> list[Message]:
        head: list[Message] = []
        if self._summary:
            head.append(
                {"role": "user", "content": f"Summary of the earlier conversation: {self._summary}"}
            )
        return head + [dict(t) for t in self._turns]

    def _compact(self) -> None:
        old, keep = self._turns[: -self._keep_last], self._turns[-self._keep_last :]
        lines = "\n".join(f"{t['role']}: {t['content']}" for t in old)
        prompt = (
            "Update the running summary of an SRE troubleshooting conversation. Keep services, "
            "symptoms, hypotheses, decisions and open questions. Reply with the summary only.\n\n"
            f"Previous summary: {self._summary or '(none)'}\n\nNew turns:\n{lines}"
        )
        self._summary = self._llm.complete([{"role": "user", "content": prompt}]).text.strip()
        self._turns = keep
