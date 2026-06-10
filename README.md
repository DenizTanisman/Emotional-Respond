# Secure CS Copilot (DEMO)

A security-first customer-service AI copilot. Raw customer text and PII live in a
**red zone**; the LLM only ever sees **pseudonymized (masked)** data in the
**green zone**. Flow: **mask → emotion → suggest → human approval**.

> Demo, not production. See `PROJECT_REPORT.md` for the prod-upgrade path.

## Status
Built phase by phase per `CLAUDE-BUILD.md`. See `CHANGELOG.md`.

## Architecture (two zones)

```
Customer text ─[RED]→ Gateway → Masking → Token Vault (encrypted)
                         │ masked text only (one-way)
                         ▼  [GREEN]
              Emotion → Brain wiki → Suggester → Output Guards
                         ▼
              Representative UI (Approve / Edit / Reject)   ← audited reveal only
```

**Boundary invariants** (enforced by `tests/test_boundary_invariants.py`):
R1 no green-zone module touches the vault · R2 one audited reveal function ·
R3 logs/transcripts are masked-only · R4 wiki is read-only at runtime.

## Run (MOCK_MODE — zero API keys)

```bash
# 1. secrets
cp .env.example .env
# generate a vault key and paste it after VAULT_KEY=
openssl rand -hex 32

# 2. backend
cd backend
/opt/anaconda3/bin/python3.12 -m venv .venv          # Python 3.12
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m spacy download en_core_web_lg     # name NER (Phase 1+)
.venv/bin/uvicorn app.main:app --port 8000

# 3. frontend (new terminal)
cd frontend
npm install
npm run dev        # http://localhost:5173
```

## Test

```bash
cd backend
.venv/bin/python -m pytest -q
```
