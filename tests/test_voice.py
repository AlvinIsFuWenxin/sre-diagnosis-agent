import pytest

from sre_agent.voice import (
    ApiAsk,
    MacSayTTS,
    VoiceLoop,
    detect_language,
    sentences,
    speakable,
)

CITE = "[concepts/workloads/pods/probes#1]"


# --- text prepared for speech
def test_citations_markdown_and_urls_are_not_read_aloud():
    text = f"A **startup probe** delays the others {CITE}.\n\n### Steps\n- Run `kubectl describe pod`\n1. See https://kubernetes.io/docs/x/ now"

    out = speakable(text)

    assert CITE not in out and "**" not in out and "###" not in out and "`" not in out
    assert "http" not in out and "startup probe" in out and "kubectl describe pod" in out


def test_code_blocks_are_replaced_by_a_spoken_pointer_in_the_language_of_the_text():
    english = speakable("Run this:\n```bash\nkubectl get pods\n```\nThen wait.")
    chinese = speakable("执行下面的命令:\n```bash\nkubectl get pods\n```\n然后等待。")

    assert "kubectl get pods" not in english and "shown on screen" in english
    assert "kubectl get pods" not in chinese and "屏幕" in chinese


@pytest.mark.parametrize(
    ("text", "language"),
    [("你好 Pod", "zh"), ("hello Pod", "en"), ("", "en"), ("为什么 OOMKilled 会发生?", "zh")],
)
def test_the_language_is_taken_from_the_script_of_the_text(text, language):
    assert detect_language(text) == language


def test_text_is_split_into_sentences_in_both_languages():
    assert sentences("First one. Second one! 第三句。第四句?") == [
        "First one.",
        "Second one!",
        "第三句。",
        "第四句?",
    ]
    assert sentences("") == []


def test_a_very_long_sentence_is_cut_so_speech_can_start_early():
    parts = sentences("word " * 200, max_chars=100)

    assert len(parts) > 1 and all(len(p) <= 100 for p in parts)


# --- speaking
def test_each_sentence_is_spoken_with_a_voice_for_its_language():
    calls = []
    tts = MacSayTTS(run=lambda cmd, **kw: calls.append(cmd))

    tts.speak("你好。Hello there.")

    assert calls == [
        ["say", "-v", "Tingting (Chinese (China mainland))", "--", "你好。"],
        ["say", "-v", "Samantha", "--", "Hello there."],
    ]


# --- the conversation loop
class Script:
    def __init__(self, items):
        self.items = list(items)

    def __call__(self, *a, **k):
        return self.items.pop(0)


class FakeRecorder:
    def __init__(self, files):
        self.files = list(files)

    def record(self):
        return self.files.pop(0)


class FakeSTT:
    def __init__(self, texts):
        self.texts = list(texts)

    def transcribe(self, path):
        return self.texts.pop(0)


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)


def loop(files, texts, answers, **kw):
    tts = FakeTTS()
    asked = []

    def ask(text):
        asked.append(text)
        return answers.pop(0)

    lp = VoiceLoop(FakeRecorder(files), FakeSTT(texts), tts, ask, out=lambda *_: None, **kw)
    return lp, tts, asked


def test_a_spoken_question_is_asked_and_the_answer_is_spoken_without_citations():
    lp, tts, asked = loop(
        ["a.wav", None],
        ["when do I use a startup probe"],
        [{"answer": f"For slow starts {CITE}.", "status": "answered"}],
    )

    turns = lp.run()

    assert (turns, asked) == (1, ["when do I use a startup probe"])
    assert tts.spoken == ["For slow starts."] and CITE not in " ".join(tts.spoken)


def test_an_exit_phrase_ends_the_conversation_without_asking():
    lp, _, asked = loop(
        ["a.wav", "b.wav"], ["thanks bye", "never reached"], [], exit_phrases=("bye", "再见")
    )

    assert lp.run() == 0 and asked == []


def test_a_chinese_exit_phrase_works_too():
    lp, _, asked = loop(["a.wav"], ["好的,再见"], [])

    assert lp.run() == 0 and asked == []


def test_silence_is_not_sent_to_the_agent_and_the_user_is_asked_to_retry():
    lp, tts, asked = loop(["a.wav", None], ["   "], [])

    assert lp.run() == 0 and asked == [] and tts.spoken and "again" in tts.spoken[0].lower()


def test_the_honest_cant_find_answer_is_spoken_like_any_other():
    msg = "I can't find this in the documentation, so I won't guess."
    lp, tts, _ = loop(
        ["a.wav", None],
        ["what is the capital of france"],
        [{"answer": msg, "status": "no_evidence"}],
    )

    lp.run()

    assert tts.spoken == [msg]


def test_a_failing_request_is_reported_aloud_and_the_loop_goes_on():
    def broken(text):
        raise RuntimeError("api down")

    tts = FakeTTS()
    lp = VoiceLoop(
        FakeRecorder(["a.wav", None]), FakeSTT(["question"]), tts, broken, out=lambda *_: None
    )

    assert lp.run() == 0
    assert tts.spoken and "failed" in tts.spoken[0].lower()


# --- the client of the API
def test_the_api_client_sends_question_session_and_topic_to_a_loopback_api():
    sent = []

    def post(url, body):
        sent.append((url, body))
        return {"answer": "ok", "status": "answered"}

    ask = ApiAsk("http://127.0.0.1:8000", session_id="voice-1", topic="sre", post=post)

    assert ask("hello")["answer"] == "ok"
    assert sent == [
        (
            "http://127.0.0.1:8000/v1/ask",
            {"question": "hello", "session_id": "voice-1", "topic": "sre"},
        )
    ]


def test_the_api_client_refuses_a_non_loopback_host():
    with pytest.raises(ValueError, match="loopback"):
        ApiAsk("http://example.com:8000", session_id="s")


def test_the_recording_is_deleted_after_it_has_been_transcribed(tmp_path):
    wav = tmp_path / "speech.wav"
    wav.write_bytes(b"RIFF")
    lp, _, _ = loop([wav, None], ["thanks bye"], [])

    lp.run()

    assert not wav.exists()


def test_the_command_line_runs_a_session_with_the_given_parts():
    from sre_agent.voice_cli import main

    spoken = FakeTTS()
    turns = main(
        [],
        recorder=FakeRecorder(["a.wav", None]),
        stt=FakeSTT(["hello"]),
        tts=spoken,
        ask=lambda text: {"answer": "hi there", "status": "answered"},
    )

    assert turns == 1 and spoken.spoken == ["hi there"]


def test_the_teach_client_sends_text_session_and_learner_and_returns_an_answer_shaped_reply():
    from sre_agent.voice import ApiTeach

    sent = []

    def post(url, body):
        sent.append((url, body))
        return {
            "reply": "Explain it in your own words.",
            "kind": "ask_explanation",
            "verdict": None,
        }

    teach = ApiTeach(
        "http://127.0.0.1:8000", session_id="v1", learner="alvin", topic="sre", post=post
    )

    out = teach("startup probe")

    assert out == {"answer": "Explain it in your own words.", "status": "ask_explanation"}
    assert sent == [
        (
            "http://127.0.0.1:8000/v1/teach",
            {"text": "startup probe", "session_id": "v1", "learner": "alvin", "topic": "sre"},
        )
    ]
