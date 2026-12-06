from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from veritas.config import MAX_TEXT_LENGTH, MAX_TURNS


class Speaker(str, Enum):
    CUSTOMER = "customer"
    AGENT = "agent"
    SYSTEM = "system"
    TOOL = "tool"


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    speaker: Speaker
    text: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    timestamp: datetime | None = None

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("turn text cannot be blank")
        if any(ord(char) < 32 and char not in "\t\n\r" for char in value):
            raise ValueError("turn text contains unsupported control characters")
        return value


class ConversationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=128)
    channel: Literal["voice", "chat", "other"] = "voice"
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    turns: list[Turn] = Field(min_length=1, max_length=MAX_TURNS)
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)

    @field_validator("conversation_id", "agent_id")
    @classmethod
    def strip_ids(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("identifier cannot be blank")
        if any(ord(char) < 32 for char in value):
            raise ValueError("identifier contains unsupported control characters")
        return value

    @model_validator(mode="after")
    def validate_metadata_size(self):
        if len(self.metadata) > 40:
            raise ValueError("metadata cannot contain more than 40 fields")
        for key, value in self.metadata.items():
            if len(key) > 80 or (isinstance(value, str) and len(value) > 500):
                raise ValueError("metadata key/value exceeds allowed size")
        return self


class Finding(BaseModel):
    policy_id: str
    policy_name: str
    severity: Severity
    category: str
    turn_index: int
    speaker: Speaker
    evidence: str
    rationale: str


class AuditResult(BaseModel):
    conversation_id: str
    agent_id: str
    audited_at: datetime
    status: Literal["clear", "flagged"]
    findings: list[Finding]
    finding_count: int
    policy_version: str
    processing_ms: float
    duplicate_submission: bool = False


class BatchAuditIn(BaseModel):
    conversations: list[ConversationIn] = Field(min_length=1, max_length=100)


class AuditSummary(BaseModel):
    total_audited: int
    flagged_conversations: int
    clear_conversations: int
    total_findings: int
    severity_counts: dict[str, int]
