from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class IncidentIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10_000)


class Incident(IncidentIn):
    id: int
    created_at: datetime


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    # With a session id the server remembers earlier questions and answers; without one it is stateless.
    session_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    topic: str | None = Field(
        default=None, pattern=r"^[a-z0-9_-]{1,32}$"
    )  # default: the configured topic


class TeachIn(BaseModel):
    text: str = Field(
        min_length=1, max_length=2000
    )  # a concept to practise, or your explanation of it
    session_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    learner: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$"
    )  # default: the session id
    topic: str | None = Field(default=None, pattern=r"^[a-z0-9_-]{1,32}$")


class TeachOut(BaseModel):
    reply: str
    kind: str
    verdict: str | None = None
    concept: str | None = None
    interaction_id: str = ""


class FeedbackIn(BaseModel):
    interaction_id: str = Field(min_length=1, max_length=32)
    rating: Literal["up", "down"]
    note: str = Field(default="", max_length=500)


class EvidenceOut(BaseModel):
    tool: str
    is_error: bool


class UsageOut(BaseModel):
    input_tokens: int
    output_tokens: int


class AskOut(BaseModel):
    answer: str
    status: str
    steps: int
    evidence: list[EvidenceOut]
    usage: UsageOut
    source: str = ""  # docs | tools | model (the model's own knowledge, not verified)
    interaction_id: str = ""  # for POST /v1/feedback; empty when recording is off
