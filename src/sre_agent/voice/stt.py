from pathlib import Path

# Whisper picks up the spelling of the terms in this hint, so they stay English in Chinese speech.
DEFAULT_PROMPT = (
    "以下是普通话和英文技术词混合的对话,例如 Kubernetes、Pod、kubectl、Prometheus、OOMKilled。"
)


class FasterWhisperSTT:
    """Speech to text with faster-whisper (optional dependency, loaded on first use).

    language=None lets the model detect the language of each recording.
    """

    def __init__(
        self,
        model_size: str = "small",
        language: str | None = None,
        compute_type: str = "int8",
        initial_prompt: str = DEFAULT_PROMPT,
    ) -> None:
        self._size, self._language = model_size, language
        self._compute, self._prompt = compute_type, initial_prompt
        self._model = None

    def transcribe(self, path: str | Path, language: str | None = None) -> str:
        if self._model is None:
            from faster_whisper import WhisperModel  # optional: uv sync --extra voice

            self._model = WhisperModel(self._size, compute_type=self._compute)
        segments, _info = self._model.transcribe(
            str(path),
            language=language or self._language,
            initial_prompt=self._prompt,
            vad_filter=True,
        )
        return " ".join(s.text.strip() for s in segments).strip()
