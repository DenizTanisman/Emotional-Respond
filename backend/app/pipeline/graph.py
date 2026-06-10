"""LangGraph pipeline (GREEN ZONE): explicit state machine over masked text.

Phase 3 shape:   analyze_emotion -> END
Phase 4 extends: emotion -> load_brain -> compose -> llm_call -> guards -> suggest

State carries ONLY masked text and derived analysis — raw PII cannot enter here
(enforced upstream by the gateway and by the R1/R3 boundary tests).
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.models import Emotion
from app.pipeline.emotion import analyze_emotion


class PipelineState(TypedDict, total=False):
    masked_text: str
    history: list[str]  # earlier masked turns, oldest first
    emotion: Emotion


def _emotion_node(state: PipelineState) -> PipelineState:
    emotion = analyze_emotion(state["masked_text"], state.get("history"))
    return {"emotion": emotion}


def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("analyze_emotion", _emotion_node)
    graph.set_entry_point("analyze_emotion")
    graph.add_edge("analyze_emotion", END)
    return graph.compile()


_compiled = None


def run_emotion(masked_text: str, history: list[str] | None = None) -> Emotion:
    """Run the pipeline up to the emotion node. Never raises."""
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    result = _compiled.invoke({"masked_text": masked_text, "history": history or []})
    return result["emotion"]
