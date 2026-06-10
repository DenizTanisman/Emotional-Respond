"""Gateway routes — the red-zone entry point.

Raw customer text enters here, is masked immediately, and ONLY the masked form
is stored/returned (R3). Conversation ids are unguessable UUIDs and every
message lookup re-checks conversation ownership (IDOR).
"""

from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request

from app import db
from app.audit.log import write_event
from app.masking.engine import MaskingEngine
from app.models import (
    MessageIn,
    MessageOut,
    Role,
    SuggestDecision,
    SuggestResponse,
)
from app.pipeline.graph import run_emotion, run_pipeline

router = APIRouter()


@lru_cache
def _masking_engine() -> MaskingEngine:
    # Singleton: spaCy model load is expensive; build once per process.
    return MaskingEngine()


def _require_conversation(conversation_id: str) -> None:
    if not db.conversation_exists(conversation_id):
        raise HTTPException(status_code=404, detail="conversation not found")


def register(limiter) -> APIRouter:
    """Attach rate-limited endpoints. Called once from main."""

    @router.post("/conversations", status_code=201)
    @limiter.limit("20/minute")
    async def create_conversation(request: Request) -> dict[str, str]:
        conv_id = db.create_conversation()
        write_event("conversation_created", conv_id)
        return {"id": conv_id}

    @router.post("/conversations/{conversation_id}/messages", status_code=201)
    @limiter.limit("60/minute")
    async def post_customer_message(
        conversation_id: str, body: MessageIn, request: Request
    ) -> MessageOut:
        _require_conversation(conversation_id)
        # One-way boundary: mask BEFORE anything is stored or returned.
        result = _masking_engine().mask(conversation_id, body.text)
        msg = db.add_message(conversation_id, Role.CUSTOMER, result.masked_text)
        write_event(
            "customer_message_masked",
            conversation_id,
            message_id=msg.id,
            detail=",".join(s.token for s in result.spans),
        )
        # Green-zone analysis on MASKED text only; never blocks message storage.
        history = [
            m.masked_text
            for m in db.list_messages(conversation_id)
            if m.role == Role.CUSTOMER and m.id != msg.id
        ]
        emotion = run_emotion(result.masked_text, history)
        db.save_analysis(msg.id, emotion)
        return msg.model_copy(update={"analysis": emotion})

    @router.post("/conversations/{conversation_id}/agent_messages", status_code=201)
    @limiter.limit("60/minute")
    async def post_agent_message(
        conversation_id: str, body: MessageIn, request: Request
    ) -> MessageOut:
        _require_conversation(conversation_id)
        # Defensive: agent text passes through masking too, so a rep pasting a
        # customer's TCKN cannot put raw PII into the green-zone transcript.
        result = _masking_engine().mask(conversation_id, body.text)
        return db.add_message(conversation_id, Role.AGENT, result.masked_text)

    @router.get("/conversations/{conversation_id}")
    @limiter.limit("120/minute")
    async def get_transcript(
        conversation_id: str, request: Request
    ) -> list[MessageOut]:
        _require_conversation(conversation_id)
        return db.list_messages(conversation_id)

    @router.post("/conversations/{conversation_id}/suggest", status_code=201)
    @limiter.limit("20/minute")
    async def suggest(conversation_id: str, request: Request) -> SuggestResponse:
        _require_conversation(conversation_id)
        customer_msgs = [
            m for m in db.list_messages(conversation_id) if m.role == Role.CUSTOMER
        ]
        if not customer_msgs:
            raise HTTPException(status_code=409, detail="no customer message yet")
        last = customer_msgs[-1]
        history = [m.masked_text for m in customer_msgs[:-1]]
        emotion, suggestion = run_pipeline(last.masked_text, history)
        suggestion_id = db.create_suggestion(
            conversation_id, last.id, suggestion.text, blocked=suggestion.blocked
        )
        write_event(
            "suggestion_created",
            conversation_id,
            message_id=last.id,
            detail=f"suggestion_id={suggestion_id}",
        )
        if suggestion.blocked:
            # §5.1: blocked drafts are logged — reason carries no draft content.
            write_event(
                "suggestion_blocked",
                conversation_id,
                message_id=last.id,
                detail=f"suggestion_id={suggestion_id},reason={suggestion.block_reason}",
            )
        return SuggestResponse(
            suggestion_id=suggestion_id, emotion=emotion, suggestion=suggestion
        )

    @router.post(
        "/conversations/{conversation_id}/suggestions/{suggestion_id}/decision"
    )
    @limiter.limit("60/minute")
    async def decide(
        conversation_id: str,
        suggestion_id: int,
        body: SuggestDecision,
        request: Request,
    ) -> dict[str, object]:
        _require_conversation(conversation_id)
        final_text = body.final_text.strip()
        if body.action in ("approve", "edit") and not final_text:
            raise HTTPException(status_code=422, detail="final_text required")
        ok = db.record_decision(
            conversation_id, suggestion_id, body.action, final_text
        )
        if not ok:  # unknown id or cross-conversation access (IDOR)
            raise HTTPException(status_code=404, detail="suggestion not found")
        write_event(
            "suggestion_decision",
            conversation_id,
            detail=f"suggestion_id={suggestion_id},action={body.action}",
        )
        sent: MessageOut | None = None
        if body.action in ("approve", "edit"):
            # Outgoing rep text goes through the same masking path as always.
            result = _masking_engine().mask(conversation_id, final_text)
            sent = db.add_message(conversation_id, Role.AGENT, result.masked_text)
        return {"ok": True, "sent_message": sent}

    return router
