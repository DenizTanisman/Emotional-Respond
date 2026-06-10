"""Frozen merge contract (§5): Pydantic models shared across the pipeline.

These are the seam between masking, gateway/UI, and pipeline. Change with care —
every zone depends on these shapes.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

# ---- Masking -----------------------------------------------------------------


class MaskSpan(BaseModel):
    """One detected PII entity and the token it was replaced with."""

    entity_type: str  # e.g. "TCKN", "IBAN", "PERSON", "PHONE", "CARD", "EMAIL"
    token: str  # e.g. "[TCKN_1]"
    start: int
    end: int


class MaskResult(BaseModel):
    """Output of the masking service. Carries NO raw PII — only masked text and
    the token list. Ciphertext stays in the vault, keyed by token."""

    masked_text: str
    spans: list[MaskSpan] = Field(default_factory=list)


# ---- Conversation / messages -------------------------------------------------


class Role(str, Enum):
    CUSTOMER = "customer"
    AGENT = "agent"


class MessageIn(BaseModel):
    """Raw customer input at the red-zone boundary. Validated, length-bounded."""

    text: str = Field(min_length=1, max_length=4000)


class MessageOut(BaseModel):
    """A stored message as seen by the green zone / UI — masked only (R3)."""

    id: int
    conversation_id: str
    role: Role
    masked_text: str
    created_at: str
    analysis: "Emotion | None" = None  # emotion line (customer messages, P3+)


class RevealOut(BaseModel):
    """Result of the single audited re-hydration call (R2)."""

    message_id: int
    revealed_text: str


# ---- Pipeline ----------------------------------------------------------------


class Emotion(BaseModel):
    emotion: str = Field(default="neutral")
    intensity: int = Field(default=1, ge=1, le=5)
    summary: str = Field(default="analysis unavailable", max_length=240)


SuggestAction = Literal["approve", "edit", "reject"]


class Suggestion(BaseModel):
    text: str
    blocked: bool = False
    block_reason: str | None = None


class SuggestResponse(BaseModel):
    suggestion_id: int
    emotion: Emotion
    suggestion: Suggestion


class SuggestDecision(BaseModel):
    """What the representative did with a suggestion."""

    action: SuggestAction
    final_text: str = Field(default="", max_length=4000)


# MessageOut.analysis forward-references Emotion (defined later in this file).
MessageOut.model_rebuild()
