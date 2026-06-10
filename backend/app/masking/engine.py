"""Masking engine — analyze raw text, replace PII with deterministic tokens,
store the originals (encrypted) in the vault. Returns a `MaskResult` carrying
ONLY masked text and the token list (never raw PII).

This is the one-way boundary: callers in the gateway hand raw text in and get
masked text out; the originals live in the red-zone vault keyed by token.
Detection rules are shared with the output guard via `app.masking.analyzer`.
"""

from __future__ import annotations

from app.masking.analyzer import (
    CHECKSUM_ENTITIES,
    REQUESTED_ENTITIES,
    build_analyzer,
    dedupe_spans,
    looks_like_name,
    resolve_type,
)
from app.models import MaskResult, MaskSpan
from app.vault.store import VaultStore


class MaskingEngine:
    def __init__(self, vault: VaultStore | None = None) -> None:
        self._analyzer = build_analyzer()
        self._vault = vault or VaultStore()

    def mask(self, conversation_id: str, text: str) -> MaskResult:
        raw_results = self._analyzer.analyze(
            text=text, language="en", entities=REQUESTED_ENTITIES, score_threshold=0.0
        )
        # Drop low-score non-checksum spans AND PERSON false-positives BEFORE
        # overlap resolution, so a spurious PERSON span can't shadow a real
        # EMAIL/PHONE that shares its offsets.
        filtered = []
        for r in raw_results:
            etype = resolve_type(r.entity_type)
            if etype not in CHECKSUM_ENTITIES and r.score < 0.35:
                continue
            if etype == "PERSON" and not looks_like_name(text[r.start : r.end]):
                continue
            filtered.append(r)
        spans = dedupe_spans(filtered)

        # Replace right-to-left so earlier offsets stay valid.
        masked = text
        out_spans: list[MaskSpan] = []
        for r in sorted(spans, key=lambda r: r.start, reverse=True):
            surface = text[r.start : r.end]
            etype = resolve_type(r.entity_type)
            token = self._vault.get_or_create_token(conversation_id, etype, surface)
            masked = masked[: r.start] + token + masked[r.end :]
            out_spans.append(
                MaskSpan(entity_type=etype, token=token, start=r.start, end=r.end)
            )

        out_spans.reverse()
        return MaskResult(masked_text=masked, spans=out_spans)
