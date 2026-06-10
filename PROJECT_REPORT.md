# Project Report — Secure CS Copilot (DEMO)

> Final deliverable per §0.4. Filled in progressively; finalized in Phase 6.

## 1. What this is
A locally runnable demo of a security-first customer-service AI copilot:
**mask → emotion → suggest → human approval**, with raw PII confined to a red zone
and the LLM restricted to a green zone that only sees masked data.

## 2. Security controls applied (mapped to §0.5)
| Control | Where | Status |
|---|---|---|
| Secrets from env only | `app/config.py`, `.env.example` | ✅ P0 |
| `.env`/`*.db`/keys gitignored from first commit | `.gitignore` | ✅ P0 |
| Strict CORS (no wildcard) | `app/main.py` | ✅ P0 |
| No stack traces in responses | `app/main.py` exception handler | ✅ P0 |
| Rate limiting | `app/main.py` (slowapi) | ✅ P0 |
| Boundary invariants R1–R4 as tests | `tests/test_boundary_invariants.py` | ✅ P0 |
| Parameterized queries only | `app/**` (SQLAlchemy) | ⏳ P1+ |
| Pydantic validation on every endpoint | `app/gateway/**` | ⏳ P2 |
| Prompt-injection defense | `app/pipeline/**` | ⏳ P4–5 |
| PII-leak output guard | `app/pipeline/guards` | ⏳ P5 |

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
_Filled in Phase 6 — the full demo script the human runs at TEST DURAĞI 4._

## 5. Known limitations
- Turkish person-name recall is NER-bound (documented, not checksum-verifiable).
- Single-process demo; no multi-tenant auth model (one implicit operator).
