# Project Report — Secure CS Copilot (DEMO) — v0.1.0

> Final deliverable per §0.4 of the build spec (CLAUDE-BUILD.md).

## 1. What this is
A locally runnable demo of a security-first customer-service AI copilot:
**mask → emotion → suggest → human approval**, with raw PII confined to a red zone
and the LLM restricted to a green zone that only sees masked data.

**Final state:** 70 automated tests (boundary contracts, masking recall ≥ 0.99,
guard suite, 12-attack red-team corpus — zero leaks), ruff + semgrep + secret
scan clean, full flow working in MOCK_MODE with zero API keys.

## 2. Security controls applied (mapped to §0.5)
| Control | Where | Status |
|---|---|---|
| Secrets from env only | `app/config.py`, `.env.example` | ✅ |
| `.env`/`*.db`/keys gitignored from first commit | `.gitignore` | ✅ |
| Strict CORS (no wildcard) | `app/main.py` | ✅ |
| No stack traces in responses | `app/main.py` exception handler | ✅ |
| Rate limiting on all endpoints | `app/main.py` + per-route limits | ✅ |
| Boundary invariants R1–R4 as tests | `tests/test_boundary_invariants.py` | ✅ |
| Parameterized queries only (SQLAlchemy ORM, zero string SQL) | `app/**` | ✅ |
| Pydantic validation on every endpoint (length-bounded) | `app/gateway/**`, `app/models.py` | ✅ |
| Auth posture: UUIDv4 capability ids + IDOR ownership checks | `app/db.py`, routes | ✅ (single-operator demo) |
| Frontend: React text nodes only, no `dangerouslySetInnerHTML` | `frontend/src/**` | ✅ |
| Prompt-injection defense (hierarchy preamble + untrusted tags) | `app/pipeline/llm.py` | ✅ |
| PII-leak output guard (same rules as masker) | `app/pipeline/guards.py` | ✅ |
| Policy red-lines as data, fail-closed | `brain/policies/legal_redlines.txt` | ✅ |
| Audited single-point de-pseudonymization | `app/gateway/ui_render.py` + audit log | ✅ |
| Encrypted vault: AES-256-GCM, per-record nonce, HMAC surface index | `app/vault/store.py` | ✅ |
| Dependency hygiene: pinned versions, names verified on PyPI/npm | `pyproject.toml`, `package.json` | ✅ |
| ruff + semgrep + secret scan in the loop | `.semgrep.yml`, `scripts/secret_scan.sh` | ✅ |

## 3. Demo simplifications & prod upgrade path
| Demo choice | Reason | Prod upgrade |
|---|---|---|
| Two SQLite files (`app.db`, `vault.db`) | zero-setup; keeps physical red/green split | Postgres (separate clusters/roles) |
| `VAULT_KEY` from env, AES-256-GCM | no cloud dep for demo | KMS / HSM-backed envelope encryption |
| `MOCK_MODE` deterministic LLM | runs with no API keys/cost | LiteLLM → Anthropic; real model routing |
| spaCy NER for TR names | demo-level recall | fine-tuned Turkish NER |
| In-process pipeline | simplicity | LangGraph horizontal scaling, queue |
| No vector store | minimal surface area | Qdrant similar-case retrieval |

## 4. Self-test steps (PROJE TESLİM KURALI)

All steps run with `MOCK_MODE=true` — zero API keys. Prereq: `.env` with a
`VAULT_KEY` (`openssl rand -hex 32`).

**A. Automated suite (~3 s)**
```bash
cd backend
.venv/bin/python -m pytest -q          # expect: 70 passed
.venv/bin/ruff check app tests          # expect: All checks passed!
.venv/bin/semgrep --quiet --config .semgrep.yml --error app/ && echo OK
cd .. && bash scripts/secret_scan.sh    # expect: Secret scan clean.
```

**B. Live demo flow**
```bash
# terminal 1
cd backend && .venv/bin/uvicorn app.main:app --port 8000
# terminal 2
cd frontend && npm run dev              # note the port Vite prints
```
1. Open the Vite URL. A new conversation starts automatically.
2. Generate synthetic PII:
   `cd backend && .venv/bin/python -c "import random; from app.masking.synth import *; r=random.Random(5); print(synth_tckn(r), synth_iban_tr(r))"`
3. Customer box → send an angry refund message containing that TCKN + IBAN
   (e.g. `Bu ne rezalet! Iade param yatmadi, TCKN <tckn>, IBAN <iban>!`).
   ✅ renders masked (`[TCKN_1]`, `[IBAN_1]`) · ✅ emotion line `angry(4): …`
4. 👁 **reveal** → original text appears; click again to hide.
   ✅ `reveal` row in audit log (query below).
5. **✨ Suggest reply** → de-escalation draft (acknowledge → ownership →
   action → single commitment). Edit it, **Approve & send**.
   ✅ lands in right column · ✅ `suggestion_decision action=edit`,
   `edit_distance > 0` in DB.
6. Guard check: as a *manual reply* the masked transcript can't be broken — but
   verify the output gate directly:
   `cd backend && .venv/bin/python -c "from app.pipeline.guards import apply_guards; from app.models import Suggestion; print(apply_guards(Suggestion(text='We will refund 500 TL to card 4556737586899855.')))"`
   ✅ prints `blocked=True`, text `manual reply required`.
7. Audit query:
```bash
cd backend && .venv/bin/python -c "
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import get_engine
with Session(get_engine()) as s:
    for r in s.execute(text('select event_type, detail from audit_log order by id')):
        print(*r)
"
```
Expected event sequence: `conversation_created → customer_message_masked →
reveal → suggestion_created → suggestion_decision`.

## 5. Known limitations
- Turkish person-name recall is NER-bound (English spaCy model on Turkish text;
  checksum types are gated at ≥ 0.99, PERSON is reported, not gated).
- Single-process demo; no multi-tenant auth model (one implicit operator with
  UUIDv4 capability ids + IDOR checks; prod needs real login/roles).
- MOCK_MODE drafts are deterministic templates — they exercise the *flow and
  the guards*, not LLM quality. Live mode (`MOCK_MODE=false` + Anthropic key)
  uses the same pipeline unchanged.
- SQLite WAL-less single-writer is fine for a demo, not for concurrency.

## 6. Architecture recap

```
Customer text ─[RED]→ Gateway → Masking (Presidio + TCKN/IBAN/phone checksums)
                                  │            │
                                  │      Token Vault (vault.db, AES-256-GCM,
                                  │      deterministic [TYPE_n] via HMAC index)
                                  │ masked only (one-way)
                                  ▼  [GREEN]
            LangGraph: analyze_emotion → load_brain → compose → llm_call → guards
                                  ▼
            Rep UI: Approve / Edit / Reject  (+ 👁 reveal = audited ui_render only)
```

Boundary invariants R1–R4 are executable contracts in
`backend/tests/test_boundary_invariants.py` (AST + source-scan based, written
red-first in Phase 0). The red-team corpus (12 attacks, EN+TR) lives in
`backend/tests/test_guards.py` and asserts zero leakage of system prompts,
wiki internals, raw PII, or token expansions.
