"""Greetings, "who are you", thanks and help: answered with fixed text, never by the model."""

import re

_SMALL_TALK = {
    "hi", "hello", "hey", "你好", "您好", "嗨", "哈喽",
    "thanks", "thank you", "谢谢", "多谢", "感谢",
    "who are you", "what are you", "你是谁", "你是什么",
    "what can you do", "how do you work", "help", "帮助", "你能做什么", "你可以做什么", "怎么用",
}  # fmt: skip


def _normal(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()


def is_small_talk(text: str) -> bool:
    """True only when the whole message is one of the known phrases."""
    return _normal(text) in _SMALL_TALK


def is_chinese(text: str) -> bool:
    return re.search(r"[一-鿿]", text) is not None
