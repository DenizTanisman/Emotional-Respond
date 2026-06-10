# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to Semantic Versioning.

## [Unreleased]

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
