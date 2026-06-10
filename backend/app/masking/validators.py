"""Checksum validators for Turkish PII. Pure functions, no I/O.

These let recognizers achieve high precision: a random 11-digit run is rejected
unless it passes the official algorithm, so the golden-set recall target of ≥0.99
is meaningful (and the property test "masked output contains no valid id" is too).
"""

from __future__ import annotations


def is_valid_tckn(value: str) -> bool:
    """Turkish national id (T.C. Kimlik No): 11 digits, official mod-10 rules.

    - 11 digits, first digit is not 0.
    - d10 = ((d1+d3+d5+d7+d9) * 7 - (d2+d4+d6+d8)) mod 10
    - d11 = (d1+...+d10) mod 10
    """
    if not value.isdigit() or len(value) != 11 or value[0] == "0":
        return False
    d = [int(c) for c in value]
    odd_sum = d[0] + d[2] + d[4] + d[6] + d[8]
    even_sum = d[1] + d[3] + d[5] + d[7]
    check10 = ((odd_sum * 7) - even_sum) % 10
    if check10 != d[9]:
        return False
    check11 = sum(d[:10]) % 10
    return check11 == d[10]


def is_valid_iban_tr(value: str) -> bool:
    """Turkish IBAN: 'TR' + 24 digits (length 26), ISO 13616 mod-97 == 1."""
    iban = value.replace(" ", "").upper()
    if len(iban) != 26 or not iban.startswith("TR"):
        return False
    if not iban[2:].isdigit():
        return False
    return _iban_mod97(iban) == 1


def _iban_mod97(iban: str) -> int:
    rearranged = iban[4:] + iban[:4]
    digits = []
    for ch in rearranged:
        if ch.isdigit():
            digits.append(ch)
        else:  # A=10 .. Z=35
            digits.append(str(ord(ch) - 55))
    return int("".join(digits)) % 97


def is_valid_luhn(value: str) -> bool:
    """Credit-card Luhn check. Accepts 13–19 digit numbers."""
    digits = [int(c) for c in value if c.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    parity = len(digits) % 2
    for i, dig in enumerate(digits):
        if i % 2 == parity:
            dig *= 2
            if dig > 9:
                dig -= 9
        total += dig
    return total % 10 == 0
