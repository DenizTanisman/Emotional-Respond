"""The SINGLE de-pseudonymization point in the whole system (R2).

`reveal_message` is the only function allowed to turn tokens back into raw PII,
it is reachable only through the UI render endpoint below, and EVERY call writes
an audit row before the revealed text leaves this module. The boundary tests
(tests/test_boundary_invariants.py) enforce that no other module defines a
reveal/unmask/rehydrate function or imports the vault.
"""

import re
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request

from app import db
from app.audit.log import write_event
from app.models import RevealOut
from app.vault.store import VaultStore

router = APIRouter()

_TOKEN_RE = re.compile(r"\[([A-Z]+)_(\d+)\]")


@lru_cache
def _vault() -> VaultStore:
    return VaultStore()


def reveal_message(conversation_id: str, message_id: int) -> RevealOut:
    """Re-hydrate one message's tokens, render-time only. Audited, always."""
    msg = db.get_message(conversation_id, message_id)
    if msg is None:  # covers IDOR: message must belong to this conversation
        raise HTTPException(status_code=404, detail="message not found")

    tokens = [m.group(0) for m in _TOKEN_RE.finditer(msg.masked_text)]
    # Audit BEFORE returning anything — a failed render still leaves a trace.
    write_event(
        "reveal",
        conversation_id,
        message_id=message_id,
        detail=",".join(tokens) if tokens else "(no tokens)",
    )

    def _substitute(match: re.Match[str]) -> str:
        original = _vault().decrypt_token(conversation_id, match.group(0))
        # Unknown token (e.g. cross-conversation forgery) stays masked.
        return original if original is not None else match.group(0)

    rendered = _TOKEN_RE.sub(_substitute, msg.masked_text)
    return RevealOut(message_id=message_id, revealed_text=rendered)


def register(limiter) -> APIRouter:
    @router.post(
        "/conversations/{conversation_id}/messages/{message_id}/reveal"
    )
    @limiter.limit("30/minute")
    async def reveal_endpoint(
        conversation_id: str, message_id: int, request: Request
    ) -> RevealOut:
        return reveal_message(conversation_id, message_id)

    return router
