"""Prepare answers for speech: drop what should not be read aloud, split into sentences."""

import re

_CITATION = re.compile(r"\s*\[[\w./-]+#\d+\]")
_CODE_BLOCK = re.compile(r"```.*?```", re.DOTALL)
_URL = re.compile(r"https?://\S+")
_CJK = re.compile(r"[㐀-䶿一-鿿]")
_SPLIT = re.compile(r"(?<=[。！？!?])\s*|(?<=\.)\s+")


def detect_language(text: str) -> str:
    """'zh' if the text has any Chinese characters, else 'en' (mixed text counts as Chinese)."""
    return "zh" if _CJK.search(text) else "en"


def speakable(text: str) -> str:
    language = detect_language(_CODE_BLOCK.sub("", text))
    pointer = "代码见屏幕。" if language == "zh" else "The code is shown on screen."
    text = _CODE_BLOCK.sub(f"\n{pointer}\n", text)
    text = _CITATION.sub("", text)
    text = _URL.sub("", text)
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.MULTILINE)  # headings
    text = re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", text, flags=re.MULTILINE)  # list markers
    text = text.replace("`", "")
    text = re.sub(r"\*{1,2}|_{2}", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def sentences(text: str, max_chars: int = 300) -> list[str]:
    """Sentences in both languages, each at most max_chars so speech can start early."""
    out: list[str] = []
    for line in text.splitlines():
        for part in _SPLIT.split(line.strip()):
            part = part.strip()
            while len(part) > max_chars:
                cut = part.rfind(" ", 0, max_chars)
                cut = cut if cut > 0 else max_chars
                out.append(part[:cut].strip())
                part = part[cut:].strip()
            if part:
                out.append(part)
    return out
