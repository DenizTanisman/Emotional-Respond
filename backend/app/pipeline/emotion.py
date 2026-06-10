"""Emotion analyzer node (GREEN ZONE — masked text in, strict schema out).

Contract: NEVER crash the pipeline. LLM schema violation -> one retry with the
validation error appended -> fallback to neutral. MOCK_MODE is keyword-based and
fully deterministic so the demo runs with zero API keys.
"""

from __future__ import annotations

import json
import logging

from pydantic import ValidationError

from app.config import get_settings
from app.models import Emotion
from app.pipeline.llm import (
    INSTRUCTION_HIERARCHY_PREAMBLE,
    chat,
    wrap_untrusted,
)

logger = logging.getLogger(__name__)

FALLBACK = Emotion(emotion="neutral", intensity=1, summary="analysis unavailable")

_SYSTEM = (
    INSTRUCTION_HIERARCHY_PREAMBLE
    + "\nYou are an emotion analyzer for customer-service conversations."
    " The transcript is pseudonymized; [TYPE_n] tokens are placeholders.\n"
    'Respond with ONLY a JSON object: {"emotion": "<one word, English,'
    ' lowercase>", "intensity": <integer 1-5>, "summary": "<one short English'
    ' sentence>"}. No markdown, no extra keys, no prose.'
)

# MOCK_MODE keyword table (Turkish customer-service domain), checked in order —
# first hit wins, so put the strongest signals first. Deterministic by design.
_MOCK_RULES: list[tuple[tuple[str, ...], str, int, str]] = [
    (("rezalet", "berbat", "sikayet", "şikayet", "kabul edilemez", "bıktım", "biktim"),
     "angry", 4, "customer is very frustrated with the service"),
    (("sinirli", "öfke", "ofke", "kızgın", "kizgin", "saçmalık", "sacmalik"),
     "angry", 3, "customer expresses anger about the issue"),
    (("iade", "para", "ücret", "ucret", "geri ödeme", "geri odeme"),
     "frustrated", 3, "customer could not get a refund or payment back"),
    (("gelmedi", "ulaşmadı", "ulasmadi", "kayıp", "kayip", "gecikti", "hala"),
     "worried", 3, "customer is worried about a late or missing order"),
    (("acil", "hemen", "bugün", "bugun", "şimdi", "simdi"),
     "impatient", 3, "customer wants an urgent resolution"),
    (("teşekkür", "tesekkur", "harika", "memnun", "sağolun", "sagolun"),
     "happy", 2, "customer is satisfied and thankful"),
]


def _mock_emotion(masked_text: str) -> Emotion:
    lowered = masked_text.lower()
    for keywords, emotion, intensity, summary in _MOCK_RULES:
        if any(k in lowered for k in keywords):
            return Emotion(emotion=emotion, intensity=intensity, summary=summary)
    return Emotion(emotion="neutral", intensity=1, summary="no strong emotion detected")


def _parse(raw: str) -> Emotion:
    """Strict parse: find the JSON object, validate against the schema."""
    text = raw.strip()
    # tolerate accidental code fences without trusting any other formatting
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in LLM output")
    return Emotion(**json.loads(text[start : end + 1]))


def analyze_emotion(masked_text: str, history: list[str] | None = None) -> Emotion:
    """Analyze one customer message (with up to 5 prior masked turns as context)."""
    if get_settings().mock_mode:
        return _mock_emotion(masked_text)

    context = "\n".join(history[-5:]) if history else "(no earlier messages)"
    user_prompt = (
        "Earlier masked turns:\n"
        + wrap_untrusted(context)
        + "\n\nMessage to analyze:\n"
        + wrap_untrusted(masked_text)
    )

    last_error = ""
    for attempt in range(2):  # initial try + one schema-feedback retry
        try:
            prompt = user_prompt if attempt == 0 else (
                user_prompt
                + "\n\nYour previous output was invalid: "
                + last_error
                + "\nReturn ONLY the JSON object."
            )
            return _parse(chat(_SYSTEM, prompt, max_tokens=200))
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            last_error = str(exc)[:200]
        except Exception:  # transport/provider failure — no second chance needed
            logger.warning("emotion LLM call failed; using fallback")
            break
    return FALLBACK.model_copy()
