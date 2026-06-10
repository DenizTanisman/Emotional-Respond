"""Append-only audit log (green zone, app.db).

Every de-pseudonymization (reveal) MUST write a row here (R2). Rows carry only
masked tokens and metadata — never the revealed values (R3). There is no update
or delete API on purpose.
"""

from __future__ import annotations

from sqlalchemy import DateTime, Integer, String, Text, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base, get_engine


class AuditEvent(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(32), index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), index=True)
    message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def write_event(
    event_type: str,
    conversation_id: str,
    message_id: int | None = None,
    detail: str = "",
) -> None:
    """Append one audit row. `detail` must contain tokens/metadata only."""
    with Session(get_engine()) as session:
        session.add(
            AuditEvent(
                event_type=event_type,
                conversation_id=conversation_id,
                message_id=message_id,
                detail=detail,
            )
        )
        session.commit()


def list_events(conversation_id: str) -> list[dict]:
    with Session(get_engine()) as session:
        rows = session.scalars(
            select(AuditEvent)
            .where(AuditEvent.conversation_id == conversation_id)
            .order_by(AuditEvent.id)
        ).all()
        return [
            {
                "id": r.id,
                "event_type": r.event_type,
                "message_id": r.message_id,
                "detail": r.detail,
                "created_at": str(r.created_at),
            }
            for r in rows
        ]
