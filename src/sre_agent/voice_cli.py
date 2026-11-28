"""Talk to the agent by voice (push to talk). Needs the API running and the voice extra:

    uv sync --extra voice
    uv run uvicorn sre_agent.main:app          # in another terminal
    uv run python -m sre_agent.voice_cli [--topic sre] [--language auto|zh|en]

Recordings are deleted after they are transcribed. Everything runs on this machine.
"""

import argparse
import uuid

from sre_agent.voice import (
    ApiAsk,
    ApiTeach,
    FasterWhisperSTT,
    MacSayTTS,
    PushToTalkRecorder,
    VoiceLoop,
)


class SilentTTS:
    def speak(self, text: str) -> None:
        pass


def main(argv: list[str] | None = None, *, recorder=None, stt=None, tts=None, ask=None) -> int:
    parser = argparse.ArgumentParser(description="Voice conversation with the agent")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--topic", default=None, help="topic name (default: the server's)")
    parser.add_argument(
        "--mode", choices=["ask", "teach"], default="ask", help="teach: Feynman tutor"
    )
    parser.add_argument("--learner", default=None, help="teach: name your progress is kept under")
    parser.add_argument("--language", choices=["auto", "zh", "en"], default="auto")
    parser.add_argument("--whisper-model", default="small", help="faster-whisper model size")
    parser.add_argument("--tts", choices=["say", "none"], default="say")
    args = parser.parse_args(argv)

    session = f"voice-{uuid.uuid4().hex[:8]}"
    loop = VoiceLoop(
        recorder or PushToTalkRecorder(),
        stt
        or FasterWhisperSTT(args.whisper_model, None if args.language == "auto" else args.language),
        tts or (MacSayTTS() if args.tts == "say" else SilentTTS()),
        ask
        or (
            ApiTeach(args.api, session, args.learner, args.topic)
            if args.mode == "teach"
            else ApiAsk(args.api, session, args.topic)
        ),
    )
    print(f"Voice session {session}. Say 'bye' or type q to leave.")
    return loop.run()


if __name__ == "__main__":
    main()
