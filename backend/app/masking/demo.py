"""CLI for TEST DURAĞI 1: mask your own sentences.

Usage:
    python -m app.masking.demo "Adım Ahmet Yılmaz, TCKN 10000000146, IBAN TR..."

Prints the masked text and the token map (no raw PII is printed except the input
you typed yourself). Requires VAULT_KEY in the environment / .env.
"""

from __future__ import annotations

import sys

from app.masking.engine import MaskingEngine


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print('Usage: python -m app.masking.demo "your sentence with PII"')
        return 2
    text = " ".join(argv[1:])
    engine = MaskingEngine()
    result = engine.mask(conversation_id="demo-cli", text=text)
    print("\n--- MASKED ---")
    print(result.masked_text)
    print("\n--- TOKENS ---")
    for span in result.spans:
        print(f"  {span.token:<12} {span.entity_type:<8} [{span.start}:{span.end}]")
    if not result.spans:
        print("  (no PII detected)")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
