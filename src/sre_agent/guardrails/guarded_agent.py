from sre_agent.agent import AgentResult, AgentRunner
from sre_agent.guardrails.checks import CITATION, check_citations, detect_injection, redact_pii
from sre_agent.llm import Message
from sre_agent.tools import NO_RESULTS

NO_EVIDENCE_ANSWER = (
    "I can't find this in the documentation or metrics I have access to, so I won't guess. "
    "Try rephrasing, or ask about Kubernetes debugging, Pod configuration or Prometheus."
)


class GuardedAgent:
    """Wraps any AgentRunner: input checks before it runs, output checks after.

    require_evidence: an answer must rest on at least one successful, non-empty tool result;
    otherwise it is replaced by an honest "can't find it" (status no_evidence), never by the
    model's memory. require_citations: when chunks were retrieved, the answer must cite them.
    """

    def __init__(
        self,
        inner: AgentRunner,
        require_citations: bool = False,
        require_evidence: bool = False,
        no_evidence_answer: str = NO_EVIDENCE_ANSWER,
    ) -> None:
        self._inner = inner
        self._require_citations, self._require_evidence = require_citations, require_evidence
        self._no_evidence_answer = no_evidence_answer

    def run(self, question: str, history: list[Message] | None = None) -> AgentResult:
        if detect_injection(question).flagged:
            return AgentResult(
                "Request refused: it looks like a prompt-injection attempt.", "refused"
            )

        result = self._inner.run(redact_pii(question).text, history)
        if result.status != "answered":
            return result

        useful = [e for e in result.evidence if not e.is_error and e.result != NO_RESULTS]
        if self._require_evidence and not useful:
            result.answer, result.status = self._no_evidence_answer, "no_evidence"
            return result

        if self._require_citations:
            retrieved = set(CITATION.findall(" ".join(e.result for e in useful)))
            # No retrieved chunks means nothing to cite (a metrics answer, for example).
            if retrieved and not check_citations(result.answer, retrieved).ok:
                result.answer = "I can't support an answer with the evidence retrieved."
                result.status = "declined"
        return result
