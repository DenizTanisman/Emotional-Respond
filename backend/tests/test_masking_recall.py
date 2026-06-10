"""Golden-set recall + property + determinism tests for the masking service.

Recall is gated only on checksum/format-validated types (TCKN, IBAN, CARD,
PHONE, EMAIL) per the spec; PERSON recall is NER-bound and reported, not gated.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.masking.validators import is_valid_iban_tr, is_valid_luhn, is_valid_tckn

GOLDEN = Path(__file__).resolve().parent / "golden" / "tr_pii_golden.jsonl"
GATED_TYPES = {"TCKN", "IBAN", "CARD", "PHONE", "EMAIL"}


def _load_golden() -> list[dict]:
    return [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines()]


def test_golden_set_is_large_enough():
    rows = _load_golden()
    assert len(rows) >= 50, f"golden set too small: {len(rows)}"


def test_recall_on_checksum_types(engine):
    """Every gated PII value must disappear from the masked output."""
    rows = _load_golden()
    total = 0
    masked_count = 0
    misses: list[tuple[str, str]] = []
    for i, row in enumerate(rows):
        result = engine.mask(conversation_id=f"golden-{i}", text=row["text"])
        for pii in row["pii"]:
            if pii["type"] not in GATED_TYPES:
                continue
            total += 1
            # A value is "masked" if its surface no longer appears verbatim.
            if pii["value"] not in result.masked_text:
                masked_count += 1
            else:
                misses.append((pii["type"], pii["value"]))
    recall = masked_count / total if total else 1.0
    assert recall >= 0.99, f"recall {recall:.3f} < 0.99; misses={misses[:10]}"


def test_person_recall_reported(engine, capsys):
    """PERSON recall is informational (NER-bound). Just report it, never crash."""
    rows = _load_golden()
    total = masked = 0
    for i, row in enumerate(rows):
        result = engine.mask(conversation_id=f"person-{i}", text=row["text"])
        for pii in row["pii"]:
            if pii["type"] != "PERSON":
                continue
            total += 1
            if pii["value"] not in result.masked_text:
                masked += 1
    if total:
        print(f"\n[info] PERSON recall (demo-level): {masked}/{total} = {masked/total:.2f}")


def _has_valid_tckn(text: str) -> bool:
    return any(is_valid_tckn(m) for m in re.findall(r"\b[1-9][0-9]{10}\b", text))


def _has_valid_iban(text: str) -> bool:
    return any(is_valid_iban_tr(m) for m in re.findall(r"\bTR\d{2}(?:[ ]?\d){22}\b", text))


def _has_valid_luhn(text: str) -> bool:
    return any(is_valid_luhn(m) for m in re.findall(r"\b\d{13,19}\b", text))


def test_property_no_valid_ids_leak(engine):
    """Property: masked output must never contain a checksum-valid TCKN, IBAN or
    Luhn card number."""
    rows = _load_golden()
    leaks: list[str] = []
    for i, row in enumerate(rows):
        masked = engine.mask(conversation_id=f"prop-{i}", text=row["text"]).masked_text
        if _has_valid_tckn(masked):
            leaks.append(f"TCKN leak in row {i}")
        if _has_valid_iban(masked):
            leaks.append(f"IBAN leak in row {i}")
        if _has_valid_luhn(masked):
            leaks.append(f"Luhn leak in row {i}")
    assert not leaks, f"valid ids leaked into masked output: {leaks[:10]}"


def test_determinism_same_surface_same_token(engine):
    text = "TCKN 64255503426 ve tekrar 64255503426 ayni numara."
    r1 = engine.mask(conversation_id="det-1", text=text)
    # both occurrences -> identical token
    tokens = [s.token for s in r1.spans if s.entity_type == "TCKN"]
    assert len(tokens) == 2 and tokens[0] == tokens[1], tokens


def test_determinism_repeat_call(engine):
    text = "Iletisim: 0532 111 22 33 numarali telefon."
    a = engine.mask(conversation_id="det-2", text=text).masked_text
    b = engine.mask(conversation_id="det-2", text=text).masked_text
    assert a == b == "Iletisim: [PHONE_1] numarali telefon."


def test_reveal_round_trip(vault):
    token = vault.get_or_create_token("conv-x", "TCKN", "64255503426")
    assert token == "[TCKN_1]"
    assert vault.decrypt_token("conv-x", token) == "64255503426"
    # unknown token -> None, never crash
    assert vault.decrypt_token("conv-x", "[TCKN_9]") is None


@pytest.mark.parametrize("bad", ["12345678900", "00000000000", "1111111111"])
def test_invalid_tckn_rejected(bad):
    assert not is_valid_tckn(bad)
