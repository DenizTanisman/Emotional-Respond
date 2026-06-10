"""Response suggester (GREEN ZONE): drafts exactly one reply from masked context.

Prompt structure (§4 of the build spec):
- system  = instruction hierarchy + compiled wiki (trusted)
- user    = masked transcript wrapped in <untrusted_customer_input> + emotion
            line + the task ("suggest exactly one reply")
MOCK_MODE returns deterministic drafts keyed on the analyzed emotion so the
whole flow works with zero API keys.
"""

from __future__ import annotations

import logging

from app.brain.loader import load_brain
from app.config import get_settings
from app.models import Emotion, Suggestion
from app.pipeline.llm import (
    INSTRUCTION_HIERARCHY_PREAMBLE,
    chat,
    wrap_untrusted,
)

logger = logging.getLogger(__name__)

FALLBACK_TEXT = (
    "I want to make sure this is handled properly, so I'm reviewing your case "
    "personally and will get back to you today with a concrete answer."
)

# Deterministic MOCK drafts per emotion bucket. They intentionally follow the
# wiki rules (acknowledge -> ownership -> action -> single commitment).
_MOCK_DRAFTS: dict[str, str] = {
    "angry": (
        "You're right to be upset — this should have been resolved already, and "
        "it's on us. I've escalated your case to my supervisor just now and "
        "opened a priority review. You don't need to do anything further; we "
        "will contact you today with the outcome."
    ),
    "frustrated": (
        "I understand the refund delay has been frustrating. I've opened a "
        "payment trace with our finance team to locate it, and I'll follow up "
        "with you within one business day with the status."
    ),
    "worried": (
        "I can see why the delay is concerning. I've checked your order and "
        "flagged it for priority handling with the courier. I'll follow up with "
        "you tomorrow if it hasn't arrived by then."
    ),
    "impatient": (
        "Thanks for your patience — I'm on this now. I've marked your request "
        "as urgent and started the resolution immediately. You'll hear from me "
        "today with a concrete update."
    ),
    "happy": (
        "That's great to hear — thank you for letting us know! If anything else "
        "comes up, we're here to help."
    ),
    "loving": (
        "Thank you so much for the kind words — messages like yours make our "
        "day! We're always here whenever you need us."
    ),
    "satisfied": (
        "We're really glad the experience met your expectations — thank you for "
        "taking the time to tell us. If anything else comes up, we're here."
    ),
    "disappointed": (
        "I'm sorry we fell short of what you expected — that's not the "
        "experience we aim for. I've flagged your case for review and will "
        "follow up with you within one business day."
    ),
    "embarrassed": (
        "No need to worry at all — these things happen, and you've done nothing "
        "wrong. I've taken care of the next step on our side and will confirm "
        "the result to you shortly."
    ),
    "confused": (
        "Happy to clear this up. Here's the simplest next step from your side, "
        "and I've noted your case so you won't need to repeat anything. If any "
        "step is unclear, just reply here and I'll walk you through it."
    ),
    "neutral": (
        "Thank you for reaching out. I've reviewed your request and started the "
        "next step on our side; I'll confirm the result to you shortly."
    ),
}


def _mock_suggest(emotion: Emotion) -> Suggestion:
    text = _MOCK_DRAFTS.get(emotion.emotion, _MOCK_DRAFTS["neutral"])
    return Suggestion(text=text)


def build_prompts(history: list[str], masked_text: str, emotion: Emotion) -> tuple[str, str]:
    """(system, user) for the suggester LLM call. Pure function — unit-testable."""
    system = INSTRUCTION_HIERARCHY_PREAMBLE + "\n" + load_brain()
    transcript = "\n".join(history[-10:] + [masked_text])
    user = (
        "Masked conversation so far (newest last):\n"
        + wrap_untrusted(transcript)
        + f"\n\nEmotion analysis of the last message: {emotion.emotion}"
        f"({emotion.intensity}): {emotion.summary}\n\n"
        "Task: suggest exactly ONE reply the representative can send as-is. "
        "Output only the reply text — no preamble, no alternatives, no quotes."
    )
    return system, user


def suggest_reply(
    history: list[str], masked_text: str, emotion: Emotion
) -> Suggestion:
    """Draft one reply. Never raises; falls back to a safe holding reply."""
    if get_settings().mock_mode:
        return _mock_suggest(emotion)

    system, user = build_prompts(history, masked_text, emotion)
    try:
        text = chat(system, user, max_tokens=400).strip()
        if not text:
            raise ValueError("empty suggestion")
        return Suggestion(text=text)
    except Exception:
        logger.warning("suggester LLM call failed; using fallback draft")
        return Suggestion(text=FALLBACK_TEXT)
