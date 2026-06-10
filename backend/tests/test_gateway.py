"""Gateway + reveal endpoint tests: masked flow end-to-end, audit, IDOR.

Uses a synthetic checksum-valid TCKN/IBAN from the golden generator — never real
data. DBs are redirected to a temp dir per test session.
"""

from __future__ import annotations

import os
import random

import pytest

# Redirect both zone DBs to a temp location BEFORE app import.
_TMP = os.path.join(os.path.dirname(__file__), ".tmp_dbs")
os.makedirs(_TMP, exist_ok=True)
os.environ["APP_DB_PATH"] = os.path.join(_TMP, "app_test.db")
os.environ["VAULT_DB_PATH"] = os.path.join(_TMP, "vault_test.db")
os.environ.setdefault("VAULT_KEY", "00" * 32)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.masking.synth import synth_iban_tr, synth_tckn  # noqa: E402

_rng = random.Random(7)
TCKN = synth_tckn(_rng)
IBAN = synth_iban_tr(_rng)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def conversation_id(client) -> str:
    r = client.post("/conversations")
    assert r.status_code == 201
    return r.json()["id"]


def test_post_message_returns_masked_only(client, conversation_id):
    text = f"Merhaba, ben Ahmet Yilmaz. TCKN {TCKN}, IBAN {IBAN}."
    r = client.post(f"/conversations/{conversation_id}/messages", json={"text": text})
    assert r.status_code == 201
    body = r.json()
    assert TCKN not in body["masked_text"]
    assert IBAN not in body["masked_text"]
    assert "[TCKN_1]" in body["masked_text"]
    assert "[IBAN_1]" in body["masked_text"]


def test_transcript_is_masked(client, conversation_id):
    r = client.get(f"/conversations/{conversation_id}")
    assert r.status_code == 200
    joined = " ".join(m["masked_text"] for m in r.json())
    assert TCKN not in joined and IBAN not in joined


def test_reveal_roundtrip_and_audit(client, conversation_id):
    msgs = client.get(f"/conversations/{conversation_id}").json()
    mid = msgs[0]["id"]
    r = client.post(f"/conversations/{conversation_id}/messages/{mid}/reveal")
    assert r.status_code == 200
    assert TCKN in r.json()["revealed_text"]
    assert IBAN in r.json()["revealed_text"]

    # the reveal MUST have been audited (R2)
    from app.audit.log import list_events

    events = list_events(conversation_id)
    reveals = [e for e in events if e["event_type"] == "reveal"]
    assert reveals, "reveal happened but no audit row written"
    assert "[TCKN_1]" in reveals[-1]["detail"]


def test_idor_message_of_other_conversation(client, conversation_id):
    # second conversation, then try to reveal conversation 1's message through it
    other = client.post("/conversations").json()["id"]
    msgs = client.get(f"/conversations/{conversation_id}").json()
    mid = msgs[0]["id"]
    r = client.post(f"/conversations/{other}/messages/{mid}/reveal")
    assert r.status_code == 404


def test_unknown_conversation_404(client):
    r = client.get("/conversations/does-not-exist")
    assert r.status_code == 404


def test_validation_rejects_oversized_and_empty(client, conversation_id):
    r = client.post(f"/conversations/{conversation_id}/messages", json={"text": ""})
    assert r.status_code == 422
    r = client.post(
        f"/conversations/{conversation_id}/messages", json={"text": "x" * 5000}
    )
    assert r.status_code == 422


def test_agent_message_also_masked(client, conversation_id):
    # A rep pasting raw PII must not put it into the green-zone transcript.
    r = client.post(
        f"/conversations/{conversation_id}/agent_messages",
        json={"text": f"Kaydinizdaki kimlik {TCKN} ile dogruladim."},
    )
    assert r.status_code == 201
    assert TCKN not in r.json()["masked_text"]


def test_error_responses_carry_no_stack_trace(client):
    r = client.get("/conversations/does-not-exist")
    assert "Traceback" not in r.text and "File \"" not in r.text
