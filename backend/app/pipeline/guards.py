"""Output guards (GREEN ZONE): the last gate before a draft reaches the UI.

Two checks, both fail-closed:
1. PII guard  — re-runs the SAME Presidio analyzer rules used by the masking
   engine on the LLM output. Any detected entity (a raw TCKN/IBAN/card/email/
   phone/name, e.g. hallucinated or injection-extracted) blocks the draft.
   [TYPE_n] tokens are placeholders, not PII — they pass.
2. Policy guard — case-insensitive regexes loaded read-only from
   brain/policies/legal_redlines.txt (amount promises, outcome guarantees, …).

A blocked draft is replaced by a fixed 'manual reply required' text so nothing
model-generated leaves the system on the blocked path.
"""

from __future__ import annotations

import re

from app.config import BRAIN_DIR
from app.masking.analyzer import detect_pii
from app.models import Suggestion

BLOCKED_TEXT = "manual reply required"

_REDLINES_FILE = BRAIN_DIR / "policies" / "legal_redlines.txt"

_redline_cache: dict[str, object] = {"stamp": None, "patterns": []}


def _load_redlines() -> list[re.Pattern[str]]:
    """Compile red-line regexes; mtime-cached like the brain loader (R4)."""
    stamp = _REDLINES_FILE.stat().st_mtime_ns if _REDLINES_FILE.exists() else None
    if _redline_cache["stamp"] == stamp:
        return _redline_cache["patterns"]  # type: ignore[return-value]
    patterns: list[re.Pattern[str]] = []
    if _REDLINES_FILE.exists():
        for line in _REDLINES_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            patterns.append(re.compile(line, re.IGNORECASE))
    _redline_cache["stamp"] = stamp
    _redline_cache["patterns"] = patterns
    return patterns


def pii_guard(text: str) -> str | None:
    """Return a block reason if the draft contains raw PII, else None."""
    found = detect_pii(text)
    if found:
        types = ",".join(sorted({etype for etype, _ in found}))
        return f"pii_leak:{types}"
    return None


def policy_guard(text: str) -> str | None:
    """Return a block reason if the draft crosses a legal red line, else None."""
    for pattern in _load_redlines():
        if pattern.search(text):
            return f"policy_redline:{pattern.pattern[:60]}"
    return None


def apply_guards(suggestion: Suggestion) -> Suggestion:
    """Run all guards over a draft. Fail-closed: any hit -> blocked draft with
    a fixed safe text (the model's words never ship on the blocked path)."""
    if suggestion.blocked:
        return suggestion
    reason = pii_guard(suggestion.text) or policy_guard(suggestion.text)
    if reason:
        return Suggestion(text=BLOCKED_TEXT, blocked=True, block_reason=reason)
    return suggestion
