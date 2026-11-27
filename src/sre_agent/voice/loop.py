import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sre_agent.voice.text import speakable

EXIT_PHRASES = ("bye", "goodbye", "quit", "再见", "退出")


class VoiceLoop:
    """record -> transcribe -> ask -> speak, until the user quits or the recorder returns None."""

    def __init__(
        self,
        recorder,
        stt,
        tts,
        ask: Callable[[str], dict[str, Any]],
        out: Callable[..., None] = print,
        exit_phrases: tuple[str, ...] = EXIT_PHRASES,
    ) -> None:
        self._recorder, self._stt, self._tts, self._ask = recorder, stt, tts, ask
        self._out, self._exit = out, exit_phrases

    def _wants_to_quit(self, text: str) -> bool:
        # Only short utterances count, so a question that mentions "exit code" is not a goodbye.
        plain = re.sub(r"[^\w\s]", "", text.lower())
        return len(plain.split()) <= 4 and len(plain) <= 20 and any(p in plain for p in self._exit)

    def run(self) -> int:
        turns = 0
        while (audio := self._recorder.record()) is not None:
            try:
                text = self._stt.transcribe(audio).strip()
            finally:
                Path(audio).unlink(missing_ok=True)  # recordings are not kept
            if not text:
                self._tts.speak("I didn't catch that. Please try again.")
                continue
            self._out(f"you: {text}")
            if self._wants_to_quit(text):
                break
            try:
                reply = self._ask(text)
            except Exception as err:  # noqa: BLE001 - one failed request must not end the session
                self._out(f"request failed: {err}")
                self._tts.speak("The request failed. Please try again.")
                continue
            self._out(f"agent [{reply.get('status', '?')}]: {reply['answer']}")
            self._tts.speak(speakable(reply["answer"]))
            turns += 1
        return turns
