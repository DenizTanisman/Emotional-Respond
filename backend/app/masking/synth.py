"""Generate SYNTHETIC but checksum-valid Turkish PII for tests/demos.

Numbers produced here pass the official validators but are deterministically
generated from a seed — they are NOT, and must not be, real persons' data. Used
only to build the golden test set (a recall test on checksum-validated types is
meaningless if the validators reject random digits).
"""

from __future__ import annotations

import random

from app.masking.validators import is_valid_iban_tr, is_valid_luhn, is_valid_tckn


def synth_tckn(rng: random.Random) -> str:
    """A valid synthetic T.C. Kimlik No."""
    while True:
        d = [rng.randint(1, 9)] + [rng.randint(0, 9) for _ in range(8)]
        odd_sum = d[0] + d[2] + d[4] + d[6] + d[8]
        even_sum = d[1] + d[3] + d[5] + d[7]
        d10 = ((odd_sum * 7) - even_sum) % 10
        d.append(d10)
        d11 = sum(d[:10]) % 10
        d.append(d11)
        s = "".join(map(str, d))
        if is_valid_tckn(s):
            return s


def synth_iban_tr(rng: random.Random) -> str:
    """A valid synthetic Turkish IBAN (TR + 24 digits)."""
    bban = "".join(str(rng.randint(0, 9)) for _ in range(22))
    rearranged = bban + "TR00"
    digits = "".join(c if c.isdigit() else str(ord(c) - 55) for c in rearranged)
    check = 98 - (int(digits) % 97)
    iban = f"TR{check:02d}{bban}"
    if not is_valid_iban_tr(iban):  # defensive: should never happen
        raise ValueError("synthetic IBAN failed its own checksum")
    return iban


def synth_card(rng: random.Random) -> str:
    """A valid synthetic 16-digit Luhn card number (test BIN 4xxxxxx)."""
    while True:
        body = [4] + [rng.randint(0, 9) for _ in range(14)]
        # compute Luhn check digit
        total = 0
        # body has 15 digits; check digit will be 16th -> parity for 16-len num
        digits = body + [0]
        parity = len(digits) % 2
        for i, dig in enumerate(digits[:-1]):
            if i % 2 == parity:
                dig *= 2
                if dig > 9:
                    dig -= 9
            total += dig
        check = (10 - (total % 10)) % 10
        s = "".join(map(str, body)) + str(check)
        if is_valid_luhn(s):
            return s


def synth_phone(rng: random.Random) -> str:
    """A Turkish mobile number, 05xx xxx xx xx form."""
    rest = "".join(str(rng.randint(0, 9)) for _ in range(8))
    return f"05{rng.randint(0, 9)}{rest[0]} {rest[1:4]} {rest[4:6]} {rest[6:8]}"
