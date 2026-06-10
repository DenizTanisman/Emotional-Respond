"""Token Vault — the RED ZONE. The only place raw PII exists, encrypted at rest.

Maps (conversation_id, token) -> AES-256-GCM ciphertext of the original PII span,
and allocates deterministic tokens so the same surface form in the same
conversation always gets the same token (e.g. `[TCKN_1]`).

Key material comes from `VAULT_KEY` (env); the process fails fast if it is
missing or not a 32-byte hex string. A fresh random nonce is used per record.
A separate HMAC subkey gives a non-reversible lookup index over surfaces, so we
never store or index plaintext PII.

R1: only `app/masking/` and the single `ui_render` function may import this.
"""

from __future__ import annotations

import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import (
    DateTime,
    LargeBinary,
    String,
    create_engine,
    func,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.config import get_settings


class _VaultBase(DeclarativeBase):
    pass


class VaultRecord(_VaultBase):
    __tablename__ = "vault"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(32))
    token: Mapped[str] = mapped_column(String(64), index=True)
    surface_hmac: Mapped[str] = mapped_column(String(64), index=True)
    nonce: Mapped[bytes] = mapped_column(LargeBinary(12))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def _load_key() -> bytes:
    raw = get_settings().vault_key.strip()
    if not raw:
        raise RuntimeError("VAULT_KEY is not set. Generate one: openssl rand -hex 32")
    try:
        key = bytes.fromhex(raw)
    except ValueError as exc:
        raise RuntimeError("VAULT_KEY must be hex (openssl rand -hex 32).") from exc
    if len(key) != 32:
        raise RuntimeError("VAULT_KEY must be 32 bytes (64 hex chars) for AES-256.")
    return key


class VaultStore:
    """Encrypted token store with deterministic token allocation.

    Construct once and reuse. Thread-safe enough for the demo (SQLite + short txns).
    """

    def __init__(self, db_url: str | None = None) -> None:
        settings = get_settings()
        self._engine = create_engine(db_url or settings.vault_db_url, future=True)
        _VaultBase.metadata.create_all(self._engine)
        master = _load_key()
        self._aes = AESGCM(master)
        # Domain-separated HMAC subkey for the non-reversible surface index.
        self._hmac_key = hashlib.sha256(master + b"surface-index-v1").digest()

    def _surface_index(self, conversation_id: str, entity_type: str, surface: str) -> str:
        msg = f"{conversation_id}|{entity_type}|{surface}".encode("utf-8")
        return hmac.new(self._hmac_key, msg, hashlib.sha256).hexdigest()

    def get_or_create_token(
        self, conversation_id: str, entity_type: str, surface: str
    ) -> str:
        """Return the stable token for `surface` in this conversation, allocating
        and encrypting a new one (`[TYPE_n]`) the first time it is seen."""
        idx = self._surface_index(conversation_id, entity_type, surface)
        with Session(self._engine) as session:
            existing = session.scalar(
                select(VaultRecord.token).where(
                    VaultRecord.conversation_id == conversation_id,
                    VaultRecord.surface_hmac == idx,
                )
            )
            if existing is not None:
                return existing

            used = session.scalar(
                select(func.count()).where(
                    VaultRecord.conversation_id == conversation_id,
                    VaultRecord.entity_type == entity_type,
                )
            )
            token = f"[{entity_type}_{(used or 0) + 1}]"
            nonce = os.urandom(12)
            ct = self._aes.encrypt(
                nonce, surface.encode("utf-8"), conversation_id.encode()
            )
            session.add(
                VaultRecord(
                    conversation_id=conversation_id,
                    entity_type=entity_type,
                    token=token,
                    surface_hmac=idx,
                    nonce=nonce,
                    ciphertext=ct,
                )
            )
            session.commit()
            return token

    def decrypt_token(self, conversation_id: str, token: str) -> str | None:
        """Decrypt one token's original value, or None if unknown.

        Low-level crypto primitive. The single *audited* de-pseudonymization entry
        point is `app/gateway/ui_render.py` (R2); reach this only through it.
        """
        with Session(self._engine) as session:
            rec = session.scalar(
                select(VaultRecord).where(
                    VaultRecord.conversation_id == conversation_id,
                    VaultRecord.token == token,
                )
            )
            if rec is None:
                return None
            try:
                pt = self._aes.decrypt(
                    rec.nonce, rec.ciphertext, conversation_id.encode()
                )
            except InvalidTag:
                return None
            return pt.decode("utf-8")
