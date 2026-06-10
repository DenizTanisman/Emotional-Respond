"""LangGraph pipeline (GREEN ZONE): explicit state machine over masked text.

Shape (Phase 4):
    analyze_emotion -> load_brain -> compose -> llm_call -> guards -> END

State carries ONLY masked text and derived analysis — raw PII cannot enter here
(enforced upstream by the gateway and by the R1/R3 boundary tests). `guards` is
a placeholder pass-through in Phase 4; Phase 5 turns it into the PII/policy
output guard.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.brain.loader import load_brain
from app.models import Emotion, Suggestion
from app.pipeline.emotion import analyze_emotion
from app.pipeline.guards import apply_guards
from app.pipeline.suggest import build_prompts, suggest_reply


class PipelineState(TypedDict, total=False):
    masked_text: str
    history: list[str]  # earlier masked turns, oldest first
    emotion: Emotion
    system_prompt: str
    user_prompt: str
    suggestion: Suggestion


def _emotion_node(state: PipelineState) -> PipelineState:
    emotion = analyze_emotion(state["masked_text"], state.get("history"))
    return {"emotion": emotion}


def _load_brain_node(state: PipelineState) -> PipelineState:
    # Cached compile; mtime-invalidated. Read-only by construction (R4).
    load_brain()
    return {}


def _compose_node(state: PipelineState) -> PipelineState:
    system, user = build_prompts(
        state.get("history", []), state["masked_text"], state["emotion"]
    )
    return {"system_prompt": system, "user_prompt": user}


def _llm_call_node(state: PipelineState) -> PipelineState:
    suggestion = suggest_reply(
        state.get("history", []), state["masked_text"], state["emotion"]
    )
    return {"suggestion": suggestion}


def _guards_node(state: PipelineState) -> PipelineState:
    # Fail-closed output gate: PII re-scan + legal red-lines (Phase 5).
    return {"suggestion": apply_guards(state["suggestion"])}


def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("analyze_emotion", _emotion_node)
    graph.add_node("load_brain", _load_brain_node)
    graph.add_node("compose", _compose_node)
    graph.add_node("llm_call", _llm_call_node)
    graph.add_node("guards", _guards_node)
    graph.set_entry_point("analyze_emotion")
    graph.add_edge("analyze_emotion", "load_brain")
    graph.add_edge("load_brain", "compose")
    graph.add_edge("compose", "llm_call")
    graph.add_edge("llm_call", "guards")
    graph.add_edge("guards", END)
    return graph.compile()


_compiled = None


def _run(masked_text: str, history: list[str] | None = None) -> PipelineState:
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    return _compiled.invoke({"masked_text": masked_text, "history": history or []})


def run_emotion(masked_text: str, history: list[str] | None = None) -> Emotion:
    """Emotion only (used on message ingest). Never raises."""
    # Single-node path: cheaper than the full graph and has no LLM suggester cost.
    return analyze_emotion(masked_text, history)


def run_pipeline(
    masked_text: str, history: list[str] | None = None
) -> tuple[Emotion, Suggestion]:
    """Full pipeline: emotion -> brain -> compose -> llm -> guards."""
    state = _run(masked_text, history)
    return state["emotion"], state["suggestion"]
