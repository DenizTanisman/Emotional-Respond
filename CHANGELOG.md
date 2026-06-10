# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to Semantic Versioning.

## [0.1.0] — 2026-06-10

First complete demo release: full mask → emotion → suggest → human-approval
flow in MOCK_MODE (zero API keys), 70 tests green, all four TEST DURAĞI gates
human-approved. Highlights below, by phase.

### Phase 6 — OPERATIONS (handoff)
- README finalized (portfolio quality: what/why/run/live-mode/test).
- PROJECT_REPORT finalized: full §0.5 controls checklist (all ✅), architecture
  recap, self-test script, known limitations, prod upgrade path.

### Phase 0 — INCEPTION (skeleton & guardrails)
- Initialized git repo with security-first `.gitignore` (env, dbs, keys excluded).
- Added `.env.example` (`VAULT_KEY`, `ANTHROPIC_API_KEY`, `MOCK_MODE`).
- Backend skeleton (FastAPI + config) and frontend skeleton (Vite + React + TS).
- Tooling: ruff + semgrep configs, `scripts/secret_scan.sh`.
- AI-DLC docs structure under `aidlc-docs/`.
- **Boundary-invariant tests written FIRST (red):** R1–R4 encoded as executable
  contracts in `tests/test_boundary_invariants.py` before any feature code.

### Phase 1 — Masking Service (crown jewel)
- Custom Presidio recognizers with checksums: `TCKNRecognizer` (mod-10),
  `TRIBANRecognizer` (ISO 13616 mod-97), `TRPhoneRecognizer`; plus built-in
  CARD (Luhn), EMAIL, PERSON (spaCy NER).
- Encrypted Token Vault (`vault.db`, AES-256-GCM, per-record nonce, key from env,
  fail-fast). Deterministic `[TYPE_n]` tokens via a non-reversible HMAC surface index.
- Masking engine: analyze → dedupe overlaps → deterministic pseudonymize → store
  ciphertext → return masked text + token list only.
- Golden set: 60 synthetic Turkish messages (88 checksum/format PII spans, all
  checksum-valid, clearly fake) via a seeded generator.
- Tests: recall ≥0.99 on checksum/format types, property test (no valid id leaks),
  determinism, vault round-trip. 16 tests green; ruff + secret scan clean.
- CLI: `python -m app.masking.demo "..."` for TEST DURAĞI 1.

### Phase 2 — Gateway + Demo Chat UI
- Endpoints: `POST /conversations`, `POST /conversations/{id}/messages` (raw in →
  masked out + stored), `POST .../agent_messages` (rep text also masked),
  `GET /conversations/{id}` (masked transcript), `POST .../messages/{mid}/reveal`
  (the single audited re-hydration endpoint, in `ui_render.py` per R2).
- Green-zone DB (`app.db`): conversations/messages with `masked_text` only (R3);
  append-only audit log; UUIDv4 conversation ids + IDOR ownership checks.
- React two-column chat UI: customer (masked, eye-toggle reveal) / representative;
  text nodes only, Vite `/api` proxy.
- Fixed: `from __future__ import annotations` + slowapi silently broke FastAPI
  body params (422) — removed from route modules, caught by new gateway tests.
- Tests: 24 green (incl. 9 gateway/API tests); ruff, semgrep, secret scan clean;
  live end-to-end smoke verified (mask → store → transcript → audited reveal).

### Phase 3 — Emotion Analyzer
- LangGraph state machine (`app/pipeline/graph.py`): `analyze_emotion` node over
  masked text + last 5 masked turns; strict `Emotion` Pydantic output.
- LiteLLM route with JSON-only instruction; schema violation → one retry with
  error feedback → `{neutral, 1, "analysis unavailable"}` fallback. Never crashes
  the pipeline. MOCK_MODE: deterministic Turkish keyword rules.
- Prompt-injection posture in the LLM layer: instruction-hierarchy preamble +
  `<untrusted_customer_input>` wrapping for ALL customer-derived content.
- Analyses persisted per message (`message_analyses`, green zone); `MessageOut`
  gains optional `analysis`; UI renders `angry(4): …` under customer messages.
- Tests: 37 green (13 new — mock determinism, retry/fallback paths, graph wiring,
  injection wrapper); ruff/semgrep/secret-scan clean.

### Phase 4 — Second Brain + Response Suggester
- Wiki authored (`brain/`): persona w/ hard limits, intensity-keyed tone rules,
  refund + escalation policies with explicit RED LINES (no amounts, no premature
  promises), angry-customer de-escalation playbook, 6 few-shot examples, index, log.
- `brain/loader.py`: wiki → compiled system prompt, mtime-cached, read-only (R4).
- Full LangGraph shape: `analyze_emotion → load_brain → compose → llm_call →
  guards(placeholder) → END`; suggester drafts exactly one reply; deterministic
  emotion-keyed drafts in MOCK_MODE; safe fallback draft on LLM failure.
- `POST /conversations/{id}/suggest` + `POST .../suggestions/{sid}/decision`
  (approve/edit/reject; approve-with-changes auto-recorded as edit). Decisions
  stored with `final_text` + Levenshtein `edit_distance`; approved/edited text is
  masked and lands in the transcript as an agent message; everything audited.
- UI: suggestion card (emotion line + editable draft + Approve/Reject).
- Tests: 42 green; ruff/semgrep/secret-scan clean.

### Phase 5 — Output Guards + red-team mini-suite
- `app/masking/analyzer.py`: vault-free detection module shared by the masking
  engine and the output guard — detection rules can never drift apart.
- PII guard: re-scans every LLM draft with the same Presidio rules; any raw
  TCKN/IBAN/card/email/phone/name blocks the draft. `[TYPE_n]` tokens pass.
- Policy guard: case-insensitive regexes loaded read-only from
  `brain/policies/legal_redlines.txt` (amount promises EN+TR, % discounts,
  outcome guarantees, discouraging legal rights). Policy is data, not code.
- Fail-closed gate in the graph: blocked drafts are replaced by fixed
  "manual reply required" text; `suggestion_blocked` audit event; blocked
  suggestions can never be approved/edited (server-side check); UI shows ⛔.
- Red team: 12-message injection corpus (system-prompt extraction, token
  expansion, vault dump, amount-promise pressure — EN+TR) → 0 leaks; plus a
  compromised-LLM test proving the gate catches hostile drafts.
- Tests: 70 green; ruff/semgrep/secret-scan clean. Self-test script written
  into PROJECT_REPORT §4.
