import json
from typing import Any

from sre_agent.agent.types import AgentResult, Budget, Evidence
from sre_agent.llm import LLMClient, Message, Usage
from sre_agent.tools import ToolError, ToolSource

SYSTEM = (
    "You are an SRE assistant. Gather evidence with the tools before answering, and do not "
    "answer from memory what a tool can look up. Retrieved document lines start with an id in "
    "square brackets, such as [path/to/page#0]. When your answer uses a retrieved document, copy "
    "that id exactly as shown, including every slash, right after the sentence it supports, "
    "for example: 'The container hit its memory limit [path/to/page#0].' Never invent ids. "
    "Answer only from tool results, never from general knowledge. If the tools return nothing "
    "relevant, say you could not find it instead of answering."
)


# Open policy: the model may answer from its own knowledge; GuardedAgent labels where the answer came from.
SYSTEM_OPEN = (
    "You are an SRE assistant. Use the tools when they can help (documentation search, cluster "
    "state). Retrieved document lines start with an id in square brackets, such as "
    "[path/to/page#0]. When your answer uses a retrieved document, copy that id exactly as shown, "
    "including every slash, right after the sentence it supports. Never invent ids. If the tools "
    "return nothing relevant, answer from your own knowledge, concisely and plainly; the system "
    "marks such answers as unverified, so do not mention the tools."
)


def _summarise(evidence: list[Evidence]) -> str:
    if not evidence:
        return "Stopped before gathering any evidence."
    lines = [f"- {e.tool}({json.dumps(e.args, sort_keys=True)}) -> {e.result}" for e in evidence]
    return "Ran out of budget before a final answer. Evidence so far:\n" + "\n".join(lines)


class LoopAgent:
    def __init__(
        self,
        llm: LLMClient,
        tools: ToolSource,
        budget: Budget | None = None,
        system: str = SYSTEM,
        nudge: str | None = None,
    ) -> None:
        self._llm, self._tools, self._budget, self._system = llm, tools, budget or Budget(), system
        # If the model tries to answer before using any tool, say this once and let it continue.
        self._nudge = nudge

    def run(self, question: str, history: list[Message] | None = None) -> AgentResult:
        history = [*(history or []), {"role": "user", "content": question}]
        evidence: list[Evidence] = []
        done: dict[str, str] = {}  # identical successful calls are answered from here
        usage, steps = Usage(), 0
        nudged = False

        def result(answer: str, status: str) -> AgentResult:
            return AgentResult(answer, status, evidence, steps, usage)

        while True:
            spent = usage.input_tokens + usage.output_tokens
            if steps >= self._budget.max_steps or spent >= self._budget.max_tokens:
                return result(_summarise(evidence), "budget_exhausted")

            reply = self._llm.complete(history, system=self._system, tools=self._tools.specs())
            steps += 1
            usage += reply.usage
            history.append({"role": "assistant", "content": reply.content})

            if reply.stop_reason == "refusal":
                return result(reply.text or "The model declined to answer.", "refused")
            calls = reply.tool_calls
            if not calls:
                if (
                    self._nudge
                    and not nudged
                    and not evidence
                    and reply.stop_reason != "max_tokens"
                ):
                    nudged = True
                    history.append({"role": "user", "content": self._nudge})
                    continue
                return result(
                    reply.text, "truncated" if reply.stop_reason == "max_tokens" else "answered"
                )

            blocks = []
            for call in calls:
                key = call.name + json.dumps(call.input, sort_keys=True)
                if key in done:
                    blocks.append(_block(call.id, done[key]))
                    continue
                try:
                    out = self._tools.run(call.name, call.input)
                    done[key] = out
                    evidence.append(Evidence(call.name, call.input, out))
                    blocks.append(_block(call.id, out))
                except ToolError as err:
                    evidence.append(Evidence(call.name, call.input, str(err), is_error=True))
                    blocks.append(_block(call.id, str(err), is_error=True))
            history.append({"role": "user", "content": blocks})


def _block(tool_use_id: str, content: str, is_error: bool = False) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use_id, "content": content}
    if is_error:
        block["is_error"] = True
    return block
