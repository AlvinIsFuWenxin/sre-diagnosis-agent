import os
import tempfile
import wave
from collections.abc import Callable
from pathlib import Path


class PushToTalkRecorder:
    """Press Enter to start, Enter again to stop. Writes a temporary 16 kHz mono WAV.

    Needs the optional `voice` dependencies and microphone permission for the terminal.
    """

    def __init__(self, sample_rate: int = 16000, input_fn: Callable[[str], str] = input) -> None:
        self._rate, self._input = sample_rate, input_fn

    def record(self) -> Path | None:
        import numpy as np  # optional: uv sync --extra voice
        import sounddevice as sd

        if self._input("Press Enter and speak (q + Enter to quit): ").strip().lower() in {
            "q",
            "quit",
        }:
            return None
        frames: list = []
        stream = sd.InputStream(
            samplerate=self._rate,
            channels=1,
            dtype="int16",
            callback=lambda data, *_: frames.append(data.copy()),
        )
        with stream:
            self._input("Listening... press Enter to stop. ")
        audio = np.concatenate(frames) if frames else np.zeros((0, 1), dtype="int16")
        fd, name = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        with wave.open(name, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self._rate)
            wav.writeframes(audio.tobytes())
        return Path(name)
