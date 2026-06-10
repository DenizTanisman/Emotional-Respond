"""Masking engine — analyze raw text, replace PII with deterministic tokens,
store the originals (encrypted) in the vault. Returns a `MaskResult` carrying
ONLY masked text and the token list (never raw PII).

This is the one-way boundary: callers in the gateway hand raw text in and get
masked text out; the originals live in the red-zone vault keyed by token.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine, RecognizerResult

from app.masking.recognizers import (
    TCKNRecognizer,
    TRIBANRecognizer,
    TRPhoneRecognizer,
)
from app.models import MaskResult, MaskSpan
from app.vault.store import VaultStore

# Presidio logs noisy "recognizer not added (language es/it/pl)" lines on startup
# because our registry is English-only by design. Quiet them.
logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)

# Presidio built-in entity names -> our compact token type names.
_BUILTIN_ENTITY_MAP = {
    "CREDIT_CARD": "CARD",
    "EMAIL_ADDRESS": "EMAIL",
    "PERSON": "PERSON",
}
# Custom recognizers already emit our names (TCKN/IBAN/PHONE).
_REQUESTED_ENTITIES = ["TCKN", "IBAN", "PHONE", "CREDIT_CARD", "EMAIL_ADDRESS", "PERSON"]

# Entities we trust on checksum alone — accept even at low NLP scores.
_CHECKSUM_ENTITIES = {"TCKN", "IBAN", "PHONE", "CARD"}


@lru_cache
def _build_analyzer() -> AnalyzerEngine:
    analyzer = AnalyzerEngine(default_score_threshold=0.0)
    registry = analyzer.registry
    for rec in (TCKNRecognizer("en"), TRIBANRecognizer("en"), TRPhoneRecognizer("en")):
        registry.add_recognizer(rec)
    return analyzer


def _resolve_type(entity_type: str) -> str:
    return _BUILTIN_ENTITY_MAP.get(entity_type, entity_type)


def _looks_like_name(surface: str) -> bool:
    """Precision filter for PERSON: the English NER over-tags lowercase Turkish
    nouns (e.g. 'numarali telefon') as names. Real names are title-cased
    alphabetic words, so require every token to start uppercase and be alphabetic.
    Over-rejecting only costs name recall (a documented demo limitation), never
    safety — checksum PII is handled by separate recognizers."""
    words = surface.split()
    if not words:
        return False
    for w in words:
        if not w[0].isupper() or not all(c.isalpha() or c in "-'" for c in w):
            return False
    return True


def _dedupe_spans(results: list[RecognizerResult]) -> list[RecognizerResult]:
    """Keep non-overlapping spans, preferring longer / higher score. Presidio
    already removes contained matches, but we harden against ties."""
    ordered = sorted(results, key=lambda r: (r.start, -(r.end - r.start), -r.score))
    kept: list[RecognizerResult] = []
    last_end = -1
    for r in ordered:
        if r.start >= last_end:
            kept.append(r)
            last_end = r.end
    return kept


class MaskingEngine:
    def __init__(self, vault: VaultStore | None = None) -> None:
        self._analyzer = _build_analyzer()
        self._vault = vault or VaultStore()

    def mask(self, conversation_id: str, text: str) -> MaskResult:
        raw_results = self._analyzer.analyze(
            text=text, language="en", entities=_REQUESTED_ENTITIES, score_threshold=0.0
        )
        # Drop low-score non-checksum spans AND PERSON false-positives BEFORE
        # overlap resolution, so a spurious PERSON span can't shadow a real
        # EMAIL/PHONE that shares its offsets.
        filtered = []
        for r in raw_results:
            etype = _resolve_type(r.entity_type)
            if etype not in _CHECKSUM_ENTITIES and r.score < 0.35:
                continue
            if etype == "PERSON" and not _looks_like_name(text[r.start : r.end]):
                continue
            filtered.append(r)
        spans = _dedupe_spans(filtered)

        # Replace right-to-left so earlier offsets stay valid.
        masked = text
        out_spans: list[MaskSpan] = []
        for r in sorted(spans, key=lambda r: r.start, reverse=True):
            surface = text[r.start : r.end]
            etype = _resolve_type(r.entity_type)
            token = self._vault.get_or_create_token(conversation_id, etype, surface)
            masked = masked[: r.start] + token + masked[r.end :]
            out_spans.append(
                MaskSpan(entity_type=etype, token=token, start=r.start, end=r.end)
            )

        out_spans.reverse()
        return MaskResult(masked_text=masked, spans=out_spans)
