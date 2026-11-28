from pathlib import Path

from fastapi.testclient import TestClient

from sre_agent.cache import MemoryCache
from sre_agent.config import Settings
from sre_agent.main import create_app
from sre_agent.repository import MemoryIncidentRepo


class FakeSTT:
    def __init__(self, text="你好 Pod"):
        self.text, self.calls = text, []

    def __call__(self, path: Path, language):
        self.calls.append((path, language, path.read_bytes()))
        return self.text


def client(stt):
    api = create_app(Settings(), repo=MemoryIncidentRepo(), cache=MemoryCache(), stt=stt)
    return TestClient(api)


def test_audio_is_transcribed_with_the_language_hint_and_the_temp_file_is_removed():
    stt = FakeSTT()
    with client(stt) as c:
        res = c.post(
            "/v1/transcribe?lang=zh", content=b"RIFFaudio", headers={"content-type": "audio/webm"}
        )

    assert res.status_code == 200 and res.json() == {"text": "你好 Pod"}
    path, language, data = stt.calls[0]
    assert language == "zh" and data == b"RIFFaudio" and not path.exists()


def test_without_a_language_the_model_detects_it():
    stt = FakeSTT()
    with client(stt) as c:
        c.post("/v1/transcribe", content=b"x")

    assert stt.calls[0][1] is None


def test_an_empty_or_oversized_upload_is_rejected_before_transcribing():
    stt = FakeSTT()
    with client(stt) as c:
        assert c.post("/v1/transcribe", content=b"").status_code == 400
        assert c.post("/v1/transcribe", content=b"x" * (11 * 1024 * 1024)).status_code == 413

    assert stt.calls == []


def test_a_language_other_than_zh_or_en_is_rejected():
    with client(FakeSTT()) as c:
        assert c.post("/v1/transcribe?lang=xx", content=b"x").status_code == 422


def test_a_missing_speech_library_is_a_clear_503_not_a_crash():
    def missing(path, language):
        raise ImportError("faster_whisper")

    with client(missing) as c:
        res = c.post("/v1/transcribe", content=b"x")

    assert res.status_code == 503 and "voice" in res.json()["detail"]


def test_a_failing_transcription_is_a_500_with_a_message_and_still_cleans_up():
    seen = []

    def broken(path, language):
        seen.append(path)
        raise RuntimeError("decode failed")

    with client(broken) as c:
        res = c.post("/v1/transcribe", content=b"x")

    assert res.status_code == 500 and not seen[0].exists()
