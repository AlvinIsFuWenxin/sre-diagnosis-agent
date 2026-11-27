import re

from sre_agent.agent import AgentResult, AgentRunner
from sre_agent.guardrails.checks import check_citations, detect_injection, redact_pii


class GuardedAgent:
    """Wraps any AgentRunner: input checks before it runs, output checks after."""

    def __init__(self, inner: AgentRunner, require_citations: bool = False) -> None:
        self._inner, self._require_citations = inner, require_citations

    def run(self, question: str) -> AgentResult:
        if detect_injection(question).flagged:
            return AgentResult(
                "Request refused: it looks like a prompt-injection attempt.", "refused"
            )

        result = self._inner.run(redact_pii(question).text)

        if self._require_citations and result.status == "answered":
            retrieved = set(
                re.findall(
                    r"\[([\w.-]+#\d+)\]",
                    " ".join(e.result for e in result.evidence if not e.is_error),
                )
            )
            # No retrieved chunks means nothing to cite; whether it should have searched is a
            # tool-selection question, measured separately.
            if retrieved and not check_citations(result.answer, retrieved).ok:
                result.answer = "I can't support an answer with the evidence retrieved."
                result.status = "declined"
        return result
