"""A topic is one TOML file in topics/: which corpus the agent searches and how it behaves there."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

TOPICS_DIR = Path(__file__).resolve().parents[2] / "topics"
_NAME = re.compile(r"^[a-z0-9_-]{1,32}$")
DEFAULT_NO_EVIDENCE = (
    "I can't find this in the documentation I have access to, so I won't guess. "
    "Try rephrasing, or ask about a topic that is covered."
)


class TopicNotFound(LookupError):
    pass


@dataclass(frozen=True)
class Topic:
    name: str
    title: str
    table: str
    min_vector_score: float | None = None
    tools: tuple[str, ...] = ("search_docs",)
    prompt: str = ""
    no_evidence_message: str = DEFAULT_NO_EVIDENCE
    golden_agent: str = ""
    no_evidence_message_zh: str = ""
    about: str = ""
    about_zh: str = ""
    ungrounded: str = (
        "refuse"  # refuse: say "can't find"; label: answer and mark it as the model's own
    )
    gates: tuple[tuple[str, float], ...] = ()  # relevance gate per embedding model
    concepts: tuple[str, ...] = ()  # suggested things to practise in the Feynman mode

    def gate_for(self, model: str) -> float | None:
        """The relevance gate calibrated for this embedding model, else the plain one."""
        return dict(self.gates).get(model, self.min_vector_score)


def _path(name: str, root: Path) -> Path:
    if not _NAME.match(name):
        raise TopicNotFound(name)
    path = root / f"{name}.toml"
    if not path.is_file():
        raise TopicNotFound(name)
    return path


def load_topic(name: str, root: Path | None = None) -> Topic:
    path = _path(name, root or TOPICS_DIR)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    for required in ("name", "title", "table"):
        if not data.get(required):
            raise ValueError(f"{path.name}: missing required field '{required}'")
    if data["name"] != name:
        raise ValueError(f"{path.name}: name '{data['name']}' does not match the file name")
    if data.get("ungrounded", "refuse") not in ("refuse", "label"):
        raise ValueError(f"{path.name}: ungrounded must be 'refuse' or 'label'")
    return Topic(
        name=data["name"],
        title=data["title"],
        table=data["table"],
        min_vector_score=data.get("min_vector_score"),
        tools=tuple(data.get("tools", ("search_docs",))),
        prompt=data.get("prompt", "").strip(),
        no_evidence_message=data.get("no_evidence_message", DEFAULT_NO_EVIDENCE),
        golden_agent=data.get("golden_agent", ""),
        no_evidence_message_zh=data.get("no_evidence_message_zh", ""),
        about=data.get("about", ""),
        about_zh=data.get("about_zh", ""),
        concepts=tuple(data.get("concepts", ())),
        ungrounded=data.get("ungrounded", "refuse"),
        gates=tuple((k, float(v)) for k, v in data.get("gates", {}).items()),
    )


def list_topics(root: Path | None = None) -> dict[str, str]:
    """Topic name -> title, for every valid topic file."""
    root = root or TOPICS_DIR
    return {
        p.stem: load_topic(p.stem, root).title
        for p in sorted(root.glob("*.toml"))
        if _NAME.match(p.stem)
    }
