# Secure CS Copilot

**A security-first customer-service AI copilot.** Raw customer text and PII live
in a physically separated **red zone**; the LLM only ever sees **pseudonymized
(masked)** data in the **green zone**. Every de-pseudonymization is audited;
every AI draft passes a fail-closed output guard before a human approves it.

Flow: **mask → emotion → suggest → human approval**.

> Local demo, not production. The prod upgrade path (Postgres, KMS, Turkish NER
> fine-tune, Qdrant retrieval) is documented in [PROJECT_REPORT.md](PROJECT_REPORT.md).

## Why

LLM copilots are useful in support, but sending customer PII to a model is a
compliance non-starter (KVKK/GDPR). This demo shows the architecture that makes
it safe — as *executable contracts*, not slideware:

- **R1** — no green-zone module can touch the token vault.
- **R2** — de-pseudonymization exists in exactly ONE audited function.
- **R3** — logs and stored transcripts contain only masked text.
- **R4** — the knowledge wiki is read-only at runtime.

These invariants were written as tests **before** the features
([test_boundary_invariants.py](backend/tests/test_boundary_invariants.py)) — if
any later change crosses a boundary, the suite goes red.

## Architecture

```
Customer text ─[RED ZONE]→ FastAPI Gateway → Masking (Presidio + TR recognizers)
                                   │                    │
                                   │            Token Vault (vault.db,
                                   │            AES-256-GCM, HMAC index)
                                   │ masked text only (one-way)
                                   ▼  [GREEN ZONE]
              LangGraph: emotion → load_brain → compose → llm_call → guards
                                   │
                                   ▼
              Representative UI — Approve / Edit / Reject
              (reveal = single audited endpoint, render-time only)
```

**Masking quality:** TCKN (official mod-10), Turkish IBAN (ISO 13616 mod-97),
phone, card (Luhn), email — recall ≥ 0.99 on a 60-message synthetic Turkish
golden set with checksum-valid fake identifiers. Person names are NER-based
(documented demo limitation).

**Output guards:** every draft is re-scanned with the *same* PII rules used for
masking, plus legal red-line regexes (no amount promises, no outcome
guarantees) loaded as data from [brain/policies/legal_redlines.txt](brain/policies/legal_redlines.txt).
A 12-attack injection corpus runs in CI — zero leaks.

## Run it (MOCK_MODE — zero API keys)

Requires Python 3.12 and Node 18+.

```bash
# 1. secrets
cp .env.example .env
openssl rand -hex 32        # paste the output after VAULT_KEY= in .env

# 2. backend
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m spacy download en_core_web_lg
.venv/bin/uvicorn app.main:app --port 8000

# 3. frontend (new terminal)
cd frontend
npm install
npm run dev                  # open the URL Vite prints
```

Type a customer message containing synthetic PII (generate valid fakes with
`python -m tests.golden.generate_golden` or the snippet in PROJECT_REPORT §4),
watch it render masked, click 👁 to reveal (audited), then ✨ Suggest reply →
edit → Approve.

### Live LLM mode
Set `MOCK_MODE=false` and `ANTHROPIC_API_KEY=sk-ant-…` in `.env`, restart the
backend. Emotion + suggestions then run through LiteLLM → Anthropic
(`LLM_MODEL`, default `claude-haiku-4-5-20251001`). Everything else — masking,
vault, guards, audit — is identical.

## Test

```bash
cd backend
.venv/bin/python -m pytest -q        # 70 tests: boundaries, recall, guards, red-team
.venv/bin/ruff check app tests
bash ../scripts/secret_scan.sh
```

## Screenshots

| Masked chat + emotion line | Suggestion card |
|---|---|
| _(add screenshot)_ | _(add screenshot)_ |

## Project docs

- [PROJECT_REPORT.md](PROJECT_REPORT.md) — security controls, self-test script, prod upgrade path
- [CHANGELOG.md](CHANGELOG.md) — phase-by-phase history
- [DECISIONS.md](DECISIONS.md) — defensive design decisions log
- [CLAUDE-BUILD.md](CLAUDE-BUILD.md) — the master build prompt this was built from
