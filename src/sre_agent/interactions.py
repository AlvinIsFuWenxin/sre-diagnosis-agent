"""Local record of every exchange, for review and for finding what the agent lacks (JSON lines, opt-in)."""

import hashlib
import json
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sre_agent.guardrails.checks import redact_pii


class InteractionLog:
    """Append-only JSONL: interaction rows and feedback rows; questions and answers are redacted."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _append(self, row: dict[str, Any]) -> None:
        line = json.dumps(row, ensure_ascii=False) + "\n"
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(line)

    def record(
        self,
        *,
        mode: str,
        topic: str,
        session: str | None,
        question: str,
        answer: str,
        status: str,
        source: str = "",
        tools: list[str] | None = None,
        steps: int = 0,
        tokens: int = 0,
        seconds: float = 0.0,
        extra: dict[str, Any] | None = None,
    ) -> str:
        iid = uuid.uuid4().hex[:12]
        self._append(
            {
                "type": "interaction",
                "id": iid,
                "ts": datetime.now(UTC).isoformat(timespec="seconds"),
                "mode": mode,
                "topic": topic,
                "session": hashlib.sha256(session.encode()).hexdigest()[:12] if session else "",
                "question": redact_pii(question).text,
                "answer": redact_pii(answer).text,
                "status": status,
                "source": source,
                "tools": tools or [],
                "steps": steps,
                "tokens": tokens,
                "seconds": round(seconds, 2),
                **(extra or {}),
            }
        )
        return iid

    def feedback(self, interaction_id: str, rating: str, note: str = "") -> bool:
        if not any(r["id"] == interaction_id for r in self._rows("interaction")):
            return False
        self._append(
            {
                "type": "feedback",
                "id": interaction_id,
                "rating": rating,
                "note": redact_pii(note).text,
                "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        )
        return True

    def _rows(self, kind: str) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # a torn or hand-edited line must not stop a review
            if row.get("type") == kind:
                rows.append(row)
        return rows

    def interactions(self) -> list[dict[str, Any]]:
        """Interaction rows with the latest feedback merged in as rating and note."""
        latest = {r["id"]: r for r in self._rows("feedback")}
        merged = []
        for row in self._rows("interaction"):
            fb = latest.get(row["id"])
            merged.append(
                {**row, "rating": fb["rating"] if fb else "", "note": fb["note"] if fb else ""}
            )
        return merged
