"""Phase 4 tests: brain loader (R4 posture), suggester, full graph, decision API."""

from __future__ import annotations

from app.brain.loader import load_brain
from app.models import Emotion
from app.pipeline.graph import run_pipeline
from app.pipeline.suggest import build_prompts, suggest_reply


def test_brain_compiles_and_caches():
    a = load_brain()
    b = load_brain()
    assert a is b or a == b
    # core sections present, in identity-first order
    assert "Persona" in a and "RED LINES" in a and "Playbook" in a
    assert a.index("Persona") < a.index("Tone rules") < a.index("Refund policy")


def test_prompts_wrap_customer_content_and_carry_brain():
    emotion = Emotion(emotion="angry", intensity=4, summary="upset about refund")
    system, user = build_prompts(["[PERSON_1] iade istiyor"], "Hala param yok!", emotion)
    assert "SECURITY RULES" in system and "Persona" in system
    assert user.count("<untrusted_customer_input>") == 1
    assert "Hala param yok!" in user
    assert "angry(4)" in user
    assert "exactly ONE reply" in user


def test_mock_suggester_is_deterministic_and_emotion_keyed():
    angry = Emotion(emotion="angry", intensity=4, summary="x")
    happy = Emotion(emotion="happy", intensity=1, summary="x")
    s1 = suggest_reply([], "Rezalet!", angry)
    s2 = suggest_reply([], "Rezalet!", angry)
    s3 = suggest_reply([], "Tesekkurler", happy)
    assert s1.text == s2.text
    assert s1.text != s3.text
    assert "supervisor" in s1.text  # de-escalation playbook shape
    assert not s1.blocked


def test_full_pipeline_returns_emotion_and_suggestion():
    emotion, suggestion = run_pipeline("Bu ne rezalet, sikayet edecegim!", [])
    assert emotion.emotion == "angry"
    assert suggestion.text
    assert not suggestion.blocked


def test_suggest_and_decision_endpoints(client_factory=None):
    import os

    os.environ.setdefault("VAULT_KEY", "00" * 32)
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        conv = client.post("/conversations").json()["id"]

        # no customer message yet -> 409
        r = client.post(f"/conversations/{conv}/suggest")
        assert r.status_code == 409

        client.post(
            f"/conversations/{conv}/messages",
            json={"text": "Bu ne rezalet! Iade param nerede?"},
        )
        r = client.post(f"/conversations/{conv}/suggest")
        assert r.status_code == 201
        body = r.json()
        sid = body["suggestion_id"]
        assert body["emotion"]["emotion"] == "angry"
        assert body["suggestion"]["text"]

        # edit + send: agent message lands in transcript, edit_distance recorded
        edited = body["suggestion"]["text"] + " — Saygilarimla."
        r = client.post(
            f"/conversations/{conv}/suggestions/{sid}/decision",
            json={"action": "edit", "final_text": edited},
        )
        assert r.status_code == 200
        assert r.json()["sent_message"]["role"] == "agent"

        from sqlalchemy.orm import Session

        from app.db import SuggestionRecord, get_engine

        with Session(get_engine()) as s:
            rec = s.get(SuggestionRecord, sid)
            assert rec.action == "edit"
            assert rec.edit_distance > 0

        # IDOR: decision through another conversation -> 404
        other = client.post("/conversations").json()["id"]
        r = client.post(
            f"/conversations/{other}/suggestions/{sid}/decision",
            json={"action": "reject", "final_text": ""},
        )
        assert r.status_code == 404
