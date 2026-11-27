import subprocess
from collections.abc import Callable

from sre_agent.voice.text import detect_language, sentences

DEFAULT_VOICES = {"zh": "Tingting (Chinese (China mainland))", "en": "Samantha"}


class MacSayTTS:
    """Speaks with the macOS `say` command, choosing a Chinese or English voice per sentence."""

    def __init__(
        self, run: Callable = subprocess.run, voices: dict[str, str] | None = None
    ) -> None:
        self._run, self._voices = run, voices or DEFAULT_VOICES

    def speak(self, text: str) -> None:
        for sentence in sentences(text):
            voice = self._voices[detect_language(sentence)]
            self._run(["say", "-v", voice, "--", sentence], check=True)
