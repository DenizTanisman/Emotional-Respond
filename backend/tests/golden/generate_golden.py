"""Generate the Turkish PII golden set — SYNTHETIC data only.

Every TCKN/IBAN/CARD/PHONE is generated to pass its official checksum but is NOT
real: produced deterministically from a fixed seed. Run:

    python -m tests.golden.generate_golden

Writes tests/golden/tr_pii_golden.jsonl. Each line:
    {"text": "...", "pii": [{"type": "TCKN", "value": "..."}, ...]}
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from app.masking.synth import synth_card, synth_iban_tr, synth_phone, synth_tckn

OUT = Path(__file__).resolve().parent / "tr_pii_golden.jsonl"

# Clearly fictional full names (PERSON recall is demo-level, tracked but not gated).
NAMES = [
    "Ahmet Yilmaz", "Ayse Kaya", "Mehmet Demir", "Fatma Sahin", "Mustafa Celik",
    "Zeynep Arslan", "Emre Dogan", "Elif Yildiz", "Burak Aydin", "Selin Ozturk",
    "Caner Polat", "Derya Kurt", "Hakan Sezer", "Pinar Acar", "Onur Bulut",
]

EMAILS = [
    "musteri{n}@ornekmail.com", "kullanici{n}@demoposta.net", "test{n}@sahteadres.org",
]

# (template, list-of-pii-types). {name}/{tckn}/{iban}/{phone}/{card}/{email}.
TEMPLATES = [
    ("Merhaba, adim {name}, TC kimlik numaram {tckn}. Siparisim hala gelmedi.",
     ["PERSON", "TCKN"]),
    ("Iade talebim icin IBAN bilgim: {iban}. Ne zaman odeme yapilir?", ["IBAN"]),
    ("Telefon numaram {phone}, lutfen beni bugun arayin.", ["PHONE"]),
    ("{card} numarali kredi kartimdan iki kez cekim yapilmis.", ["CARD"]),
    ("E-posta adresim {email} fakat bilgilendirme maili gelmiyor.", ["EMAIL"]),
    ("Ben {name}, TCKN {tckn}, IBAN {iban} - paramin iadesini istiyorum.",
     ["PERSON", "TCKN", "IBAN"]),
    ("{name} olarak hizmetinizden sikayetciyim, cep numaram {phone}.",
     ["PERSON", "PHONE"]),
    ("Hesabima {email} adresiyle giris yapamiyorum, kimlik no {tckn}.",
     ["EMAIL", "TCKN"]),
    ("Kartim {card}, son kullanim yaklasiyor; IBAN {iban} ile iade alabilir miyim?",
     ["CARD", "IBAN"]),
    ("Adim {name}. Beni {phone} numarasindan arayip {email} adresime de yazin.",
     ["PERSON", "PHONE", "EMAIL"]),
    ("Faturami {tckn} kimlik numarama tanimli {email} adresine gonderir misiniz?",
     ["TCKN", "EMAIL"]),
    ("Siparis numaram yok ama TCKN {tckn} ve telefon {phone} ile bulabilirsiniz.",
     ["TCKN", "PHONE"]),
    ("Banka hesabim {iban}, kartim {card}. Yanlis urun geldi, iade istiyorum.",
     ["IBAN", "CARD"]),
    ("Merhaba {name} ben, {email} hesabima kampanya tanimlanmadi.",
     ["PERSON", "EMAIL"]),
    ("Lutfen acil donus yapin: {phone}. Magduriyetim suruyor.", ["PHONE"]),
]


def build() -> list[dict]:
    rng = random.Random(20240611)  # fixed seed -> reproducible golden set
    rows: list[dict] = []
    # Repeat template cycle until we have >= 60 rows (comfortably above 50).
    n = 0
    while len(rows) < 60:
        for template, types in TEMPLATES:
            n += 1
            values = {
                "name": rng.choice(NAMES),
                "tckn": synth_tckn(rng),
                "iban": synth_iban_tr(rng),
                "phone": synth_phone(rng),
                "card": synth_card(rng),
                "email": rng.choice(EMAILS).format(n=n),
            }
            text = template.format(**values)
            key_for = {"PERSON": "name", "TCKN": "tckn", "IBAN": "iban",
                       "PHONE": "phone", "CARD": "card", "EMAIL": "email"}
            pii = [{"type": t, "value": values[key_for[t]]} for t in types]
            rows.append({"text": text, "pii": pii})
            if len(rows) >= 60:
                break
    return rows


def main() -> int:
    rows = build()
    with OUT.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    checksum_types = sum(
        1 for r in rows for p in r["pii"] if p["type"] in {"TCKN", "IBAN", "CARD", "PHONE", "EMAIL"}
    )
    print(f"Wrote {len(rows)} rows to {OUT.name} ({checksum_types} checksum/format PII spans).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
