"""PII *detection* only — no vault, no storage. Safe to import from the green
zone (the output guard re-scans LLM drafts with exactly these rules, so the
guard and the masker can never drift apart)."""

from __future__ import annotations

import logging
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine, RecognizerResult

from app.masking.recognizers import (
    TCKNRecognizer,
    TRIBANRecognizer,
    TRPhoneRecognizer,
)

# Presidio logs noisy "recognizer not added (language es/it/pl)" lines on startup
# because our registry is English-only by design. Quiet them.
logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)

# Presidio built-in entity names -> our compact token type names.
BUILTIN_ENTITY_MAP = {
    "CREDIT_CARD": "CARD",
    "EMAIL_ADDRESS": "EMAIL",
    "PERSON": "PERSON",
}
# Custom recognizers already emit our names (TCKN/IBAN/PHONE).
REQUESTED_ENTITIES = ["TCKN", "IBAN", "PHONE", "CREDIT_CARD", "EMAIL_ADDRESS", "PERSON"]

# Entities we trust on checksum alone — accept even at low NLP scores.
CHECKSUM_ENTITIES = {"TCKN", "IBAN", "PHONE", "CARD"}


@lru_cache
def build_analyzer() -> AnalyzerEngine:
    analyzer = AnalyzerEngine(default_score_threshold=0.0)
    registry = analyzer.registry
    for rec in (TCKNRecognizer("en"), TRIBANRecognizer("en"), TRPhoneRecognizer("en")):
        registry.add_recognizer(rec)
    return analyzer


def resolve_type(entity_type: str) -> str:
    return BUILTIN_ENTITY_MAP.get(entity_type, entity_type)


def looks_like_name(surface: str) -> bool:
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


def dedupe_spans(results: list[RecognizerResult]) -> list[RecognizerResult]:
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


def detect_pii(text: str) -> list[tuple[str, str]]:
    """Return [(entity_type, surface)] using the SAME acceptance rules as the
    masking engine (checksum types always; others score-gated; PERSON
    title-case-filtered)."""
    results = build_analyzer().analyze(
        text=text, language="en", entities=REQUESTED_ENTITIES, score_threshold=0.0
    )
    found: list[tuple[str, str]] = []
    for r in dedupe_spans(results):
        etype = resolve_type(r.entity_type)
        surface = text[r.start : r.end]
        if etype not in CHECKSUM_ENTITIES and r.score < 0.35:
            continue
        if etype == "PERSON" and not looks_like_name(surface):
            continue
        found.append((etype, surface))
    return found
