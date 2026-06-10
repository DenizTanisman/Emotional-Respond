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
