"""Second-brain loader: compile the wiki into one system prompt, cached.

R4: wiki files are opened READ-ONLY and only here. Cache is invalidated when any
file's mtime changes, so editing the wiki (via git / editor) takes effect on the
next request without a restart — but nothing at runtime can write back.
"""

from __future__ import annotations

from pathlib import Path

from app.config import BRAIN_DIR

# Compilation order matters: identity first, then tone, policies, playbooks,
# then few-shot examples closest to the task.
_WIKI_ORDER = [
    "persona.md",
    "tone.md",
    "policies/refund.md",
    "policies/escalation.md",
    "playbooks/angry_customer.md",
    "examples/approved_responses.md",
]

_cache: dict[str, object] = {"stamp": None, "prompt": ""}


def _wiki_files() -> list[Path]:
    return [BRAIN_DIR / rel for rel in _WIKI_ORDER]


def _current_stamp() -> tuple:
    return tuple(
        (str(p), p.stat().st_mtime_ns) for p in _wiki_files() if p.exists()
    )


def load_brain() -> str:
    """Return the compiled system prompt (cached until a wiki file changes)."""
    stamp = _current_stamp()
    if _cache["stamp"] == stamp:
        return _cache["prompt"]  # type: ignore[return-value]

    sections: list[str] = []
    for path in _wiki_files():
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")  # read-only access (R4)
        rel = path.relative_to(BRAIN_DIR).as_posix()
        sections.append(f"<!-- {rel} -->\n{text.strip()}")

    prompt = "\n\n---\n\n".join(sections)
    _cache["stamp"] = stamp
    _cache["prompt"] = prompt
    return prompt
