from datetime import datetime

from pydantic import BaseModel, Field


class IncidentIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10_000)


class Incident(IncidentIn):
    id: int
    created_at: datetime


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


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
