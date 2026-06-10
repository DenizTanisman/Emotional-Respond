"""GREEN-ZONE database (app.db): conversations and messages.

R3: `masked_text` is the ONLY text column — raw customer text never lands here.
The red-zone token store is a physically separate database behind app/vault (R1).
"""

from __future__ import annotations

import uuid
from functools import lru_cache

from sqlalchemy import DateTime, ForeignKey, String, Text, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.config import get_settings
from app.models import Emotion, MessageOut, Role


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    masked_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MessageAnalysis(Base):
    """Emotion line per customer message (green zone, derived from masked text)."""

    __tablename__ = "message_analyses"

    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id"), primary_key=True
    )
    emotion: Mapped[str] = mapped_column(String(32))
    intensity: Mapped[int]
    summary: Mapped[str] = mapped_column(String(240))


class SuggestionRecord(Base):
    """One LLM draft + what the representative did with it (green zone)."""

    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"))
    suggestion_text: Mapped[str] = mapped_column(Text)
    blocked: Mapped[bool] = mapped_column(default=False)
    action: Mapped[str] = mapped_column(String(16), default="pending")
    final_text: Mapped[str] = mapped_column(Text, default="")
    edit_distance: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


@lru_cache
def get_engine():
    engine = create_engine(get_settings().app_db_url, future=True)
    Base.metadata.create_all(engine)
    return engine


def create_conversation() -> str:
    conv_id = str(uuid.uuid4())
    with Session(get_engine()) as session:
        session.add(Conversation(id=conv_id))
        session.commit()
    return conv_id


def conversation_exists(conversation_id: str) -> bool:
    with Session(get_engine()) as session:
        return (
            session.scalar(
                select(Conversation.id).where(Conversation.id == conversation_id)
            )
            is not None
        )


def add_message(conversation_id: str, role: Role, masked_text: str) -> MessageOut:
    with Session(get_engine()) as session:
        msg = Message(
            conversation_id=conversation_id, role=role.value, masked_text=masked_text
        )
        session.add(msg)
        session.commit()
        session.refresh(msg)
        return _to_out(msg)


def save_analysis(message_id: int, emotion: Emotion) -> None:
    with Session(get_engine()) as session:
        session.merge(
            MessageAnalysis(
                message_id=message_id,
                emotion=emotion.emotion,
                intensity=emotion.intensity,
                summary=emotion.summary,
            )
        )
        session.commit()


def _analysis_for(session: Session, message_id: int) -> Emotion | None:
    row = session.get(MessageAnalysis, message_id)
    if row is None:
        return None
    return Emotion(emotion=row.emotion, intensity=row.intensity, summary=row.summary)


def get_message(conversation_id: str, message_id: int) -> MessageOut | None:
    with Session(get_engine()) as session:
        msg = session.get(Message, message_id)
        # IDOR check: the message must belong to the conversation in the URL.
        if msg is None or msg.conversation_id != conversation_id:
            return None
        return _to_out(msg, _analysis_for(session, msg.id))


def list_messages(conversation_id: str) -> list[MessageOut]:
    with Session(get_engine()) as session:
        rows = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
        ).all()
        return [_to_out(m, _analysis_for(session, m.id)) for m in rows]


def create_suggestion(
    conversation_id: str, message_id: int, suggestion_text: str, blocked: bool = False
) -> int:
    with Session(get_engine()) as session:
        rec = SuggestionRecord(
            conversation_id=conversation_id,
            message_id=message_id,
            suggestion_text=suggestion_text,
            blocked=blocked,
        )
        session.add(rec)
        session.commit()
        session.refresh(rec)
        return rec.id


def record_decision(
    conversation_id: str, suggestion_id: int, action: str, final_text: str
) -> bool:
    """Store the rep's decision. Returns False if the suggestion doesn't belong
    to this conversation (IDOR) or doesn't exist."""
    with Session(get_engine()) as session:
        rec = session.get(SuggestionRecord, suggestion_id)
        if rec is None or rec.conversation_id != conversation_id:
            return False
        if rec.blocked and action in ("approve", "edit"):
            return False  # a guard-blocked draft can never be sent
        rec.action = action
        rec.final_text = final_text
        rec.edit_distance = (
            _levenshtein(rec.suggestion_text, final_text) if final_text else 0
        )
        session.commit()
        return True


def _levenshtein(a: str, b: str) -> int:
    """Plain DP edit distance — small strings, no dependency needed."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            cur.append(
                min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            )
        prev = cur
    return prev[-1]


def _to_out(msg: Message, analysis: Emotion | None = None) -> MessageOut:
    return MessageOut(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=Role(msg.role),
        masked_text=msg.masked_text,
        created_at=str(msg.created_at),
        analysis=analysis,
    )
