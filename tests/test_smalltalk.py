import pytest

from sre_agent.agent import AgentResult
from sre_agent.guardrails import GuardedAgent
from sre_agent.guardrails.smalltalk import is_small_talk
from sre_agent.llm import Usage


@pytest.mark.parametrize(
    "text",
    [
        "who are you",
        "Who are you?",
        "你是谁",
        "你是谁？",
        "hi",
        "Hello!",
        "你好",
        "谢谢",
        "thanks",
        "what can you do",
        "你能做什么",
        "help",
        "帮助",
    ],
)
def test_greetings_identity_thanks_and_help_are_small_talk(text):
    assert is_small_talk(text)


@pytest.mark.parametrize(
    "text",
    [
        "who owns the oom-demo pod",
        "你好，oom-demo 为什么重启",
        "startup probe",
        "help me debug CrashLoopBackOff",
        "thanks to the probe the pod waits",
    ],
)
def test_real_questions_are_not_small_talk(text):
    assert not is_small_talk(text)


class Stub:
    def __init__(self):
        self.asked = []

    def run(self, question, history=None):
        self.asked.append(question)
        return AgentResult("model answer", "answered", [], 1, Usage())


def guarded(inner=None, **kw):
    return GuardedAgent(
        inner or Stub(),
        require_evidence=True,
        no_evidence_answer="EN no evidence",
        no_evidence_answer_zh="ZH 没有依据",
        about="EN about",
        about_zh="ZH 关于我",
        **kw,
    )


def test_small_talk_gets_the_about_text_in_the_language_of_the_message_and_never_reaches_the_model():
    inner = Stub()
    g = guarded(inner)

    en, zh = g.run("who are you"), g.run("你是谁")

    assert (en.status, en.answer) == ("small_talk", "EN about")
    assert (zh.status, zh.answer) == ("small_talk", "ZH 关于我")
    assert inner.asked == []


def test_a_chinese_question_without_evidence_gets_the_chinese_honest_message():
    g = guarded()

    assert g.run("为什么会这样").answer == "ZH 没有依据"
    assert g.run("why is this").answer == "EN no evidence"


def test_without_an_about_text_small_talk_goes_to_the_agent_as_before():
    inner = Stub()

    result = GuardedAgent(inner).run("who are you")

    assert result.status == "answered" and inner.asked == ["who are you"]


# --- a correct, grounded answer without citations is retried once instead of being thrown away
from sre_agent.agent import Evidence


class Sequence:
    def __init__(self, answers):
        self.answers, self.asked = list(answers), []

    def run(self, question, history=None):
        self.asked.append(question)
        ev = [Evidence("search_docs", {}, "[docs/a#0] A fact.")]
        return AgentResult(self.answers.pop(0), "answered", ev, 1, Usage())


def cite_guard(inner):
    return GuardedAgent(inner, require_evidence=True, require_citations=True)


def test_an_answer_without_citations_is_retried_once_with_a_reminder_and_kept_when_it_cites():
    inner = Sequence(["A plain answer.", "A fact [docs/a#0]."])

    result = cite_guard(inner).run("what is the fact?")

    assert result.status == "answered" and "[docs/a#0]" in result.answer
    assert len(inner.asked) == 2 and "cite" in inner.asked[1].lower()
    assert inner.asked[1].startswith("what is the fact?")


def test_still_without_citations_after_the_retry_it_is_declined():
    inner = Sequence(["Plain.", "Still plain."])

    result = cite_guard(inner).run("q")

    assert result.status == "declined" and len(inner.asked) == 2


def test_an_invented_citation_is_not_retried():
    inner = Sequence(["Wrong [made/up#9]."])

    result = cite_guard(inner).run("q")

    assert result.status == "declined" and len(inner.asked) == 1
