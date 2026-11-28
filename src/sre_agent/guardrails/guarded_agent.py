import re

from sre_agent.agent import AgentResult, AgentRunner
from sre_agent.guardrails.checks import CITATION, check_citations, detect_injection, redact_pii
from sre_agent.guardrails.smalltalk import is_chinese, is_small_talk
from sre_agent.llm import Message
from sre_agent.tools import is_empty_result

NO_EVIDENCE_ANSWER = (
    "I can't find this in the documentation or metrics I have access to, so I won't guess. "
    "Try rephrasing, or ask about Kubernetes debugging, Pod configuration or Prometheus."
)

CITATION_ANY = re.compile(r"\[([^\]\s]+#\d+)\]")
MODEL_NOTE = (
    "[Answered by the model from its own knowledge, not verified against the docs or tools]"
)
MODEL_NOTE_ZH = "【模型直接回答，未经文档或工具核实】"
CITE_REMINDER = (
    "(Answer only from the tool results and cite each source you use as [id], "
    "with the id shown in the tool result.)"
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
        no_evidence_answer_zh: str | None = None,
        about: str | None = None,
        about_zh: str | None = None,
        ungrounded: str = "refuse",
    ) -> None:
        if ungrounded not in ("refuse", "label"):
            raise ValueError(f"ungrounded must be 'refuse' or 'label', got {ungrounded!r}")
        self._label = ungrounded == "label"
        self._inner = inner
        self._require_citations, self._require_evidence = require_citations, require_evidence
        self._no_evidence_answer = no_evidence_answer
        self._no_evidence_zh = no_evidence_answer_zh or no_evidence_answer
        self._about, self._about_zh = about, about_zh or about

    def run(self, question: str, history: list[Message] | None = None) -> AgentResult:
        if detect_injection(question).flagged:
            return AgentResult(
                "Request refused: it looks like a prompt-injection attempt.", "refused"
            )

        if self._about and is_small_talk(question):  # fixed text, no model call
            zh = is_chinese(question)
            return AgentResult(self._about_zh if zh else self._about, "small_talk")

        clean = redact_pii(question).text
        result = self._inner.run(clean, history)
        if result.status != "answered":
            return result

        useful = [e for e in result.evidence if not e.is_error and not is_empty_result(e.result)]
        if self._label:
            return self._label_source(result, useful, clean, history, question)
        if self._require_evidence and not useful:
            zh = is_chinese(question)
            result.answer = self._no_evidence_zh if zh else self._no_evidence_answer
            result.status = "no_evidence"
            return result

        if self._require_citations:
            retrieved = set(CITATION.findall(" ".join(e.result for e in useful)))
            # No retrieved chunks means nothing to cite (a metrics answer, for example).
            if retrieved and not check_citations(result.answer, retrieved).ok:
                # A grounded answer that merely forgot its citations gets one more try; an
                # invented citation does not.
                if not CITATION.findall(result.answer):
                    again = self._inner.run(f"{clean}\n\n{CITE_REMINDER}", history)
                    if again.status == "answered":
                        result = again
                        retrieved |= set(
                            CITATION.findall(
                                " ".join(e.result for e in again.evidence if not e.is_error)
                            )
                        )
                if not check_citations(result.answer, retrieved).ok:
                    result.answer = "I can't support an answer with the evidence retrieved."
                    result.status = "declined"
        return result

    def _label_source(self, result, useful, clean, history, question) -> AgentResult:
        """Open policy: keep the answer and say where it came from (docs, tools or the model alone)."""
        retrieved = set(CITATION.findall(" ".join(e.result for e in useful)))
        if not useful:
            return self._mark_model(result, question)
        if not retrieved:  # tools that return facts, not documents (cluster state, metrics)
            result.source = "tools"
            return result
        if not CITATION.findall(result.answer):  # grounded but forgot to cite: one more try
            again = self._inner.run(f"{clean}\n\n{CITE_REMINDER}", history)
            if again.status == "answered":
                result = again
        if check_citations(result.answer, retrieved).ok:
            result.source = "docs"
            return result
        result.answer = CITATION_ANY.sub(
            lambda m: m.group(0) if m.group(1) in retrieved else "", result.answer
        ).strip()
        return self._mark_model(result, question)

    def _mark_model(self, result, question) -> AgentResult:
        note = MODEL_NOTE_ZH if is_chinese(question) else MODEL_NOTE
        result.answer, result.source = f"{note}\n\n{result.answer}", "model"
        return result
