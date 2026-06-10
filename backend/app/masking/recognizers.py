"""Custom Presidio recognizers for Turkish PII.

Each combines a permissive regex (high recall) with a checksum in
`validate_result` (high precision). `validate_result` returning False discards
the match, True boosts confidence, None leaves it to the score.
"""

from __future__ import annotations

import re

from presidio_analyzer import Pattern, PatternRecognizer

from app.masking.validators import is_valid_iban_tr, is_valid_tckn

# Entity type names used throughout the system (must match models / vault tokens).
TCKN = "TCKN"
TR_IBAN = "IBAN"
TR_PHONE = "PHONE"


class TCKNRecognizer(PatternRecognizer):
    """11-digit T.C. Kimlik No, first digit non-zero, official mod-10 checksum."""

    def __init__(self, language: str = "en") -> None:
        patterns = [Pattern(name="tckn", regex=r"\b[1-9][0-9]{10}\b", score=0.3)]
        super().__init__(
            supported_entity=TCKN,
            patterns=patterns,
            context=["tc", "tckn", "kimlik", "tc no", "kimlik no"],
            supported_language=language,
        )

    def validate_result(self, pattern_text: str) -> bool | None:
        return True if is_valid_tckn(pattern_text) else False


class TRIBANRecognizer(PatternRecognizer):
    """Turkish IBAN: TR + 24 digits (spaces tolerated), ISO 13616 mod-97."""

    def __init__(self, language: str = "en") -> None:
        patterns = [
            Pattern(
                name="tr_iban",
                # TR, 2 check digits, then 22 digits possibly grouped by spaces.
                regex=r"\bTR\d{2}(?:[ ]?\d){22}\b",
                score=0.4,
            )
        ]
        super().__init__(
            supported_entity=TR_IBAN,
            patterns=patterns,
            context=["iban", "hesap", "banka"],
            supported_language=language,
        )

    def validate_result(self, pattern_text: str) -> bool | None:
        return True if is_valid_iban_tr(pattern_text) else False


class TRPhoneRecognizer(PatternRecognizer):
    """Turkish mobile numbers: +90 / 0 followed by 5xx and 8 digits."""

    def __init__(self, language: str = "en") -> None:
        patterns = [
            Pattern(
                name="tr_phone",
                regex=r"(?:\+90|0)[ ]?5\d{2}[ \-]?\d{3}[ \-]?\d{2}[ \-]?\d{2}\b",
                score=0.6,
            )
        ]
        super().__init__(
            supported_entity=TR_PHONE,
            patterns=patterns,
            context=["telefon", "tel", "cep", "numara", "ara"],
            supported_language=language,
        )

    def validate_result(self, pattern_text: str) -> bool | None:
        # Require exactly 11 national digits (0 + 10) once separators are stripped.
        digits = re.sub(r"\D", "", pattern_text)
        if digits.startswith("90"):
            digits = digits[2:]
        if not digits.startswith("0"):
            digits = "0" + digits
        return len(digits) == 11 and digits[1] == "5"
