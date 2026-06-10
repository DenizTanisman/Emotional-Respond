# Intent (AI-DLC)

The `CLAUDE-BUILD.md` master prompt is the canonical Intent. This file tracks the
working interpretation used during construction.

## Units (Phases)
- **INCEPTION** — Phase 0: skeleton, guardrails, boundary-invariant tests (red).
- **CONSTRUCTION** — Phases 1–5: masking, gateway+UI, emotion, brain+suggester, guards.
- **OPERATIONS** — Phase 6: handoff (README, report, changelog, push).

## Frozen merge contract (per §5)
- `backend/app/models.py` — Pydantic models shared across the pipeline.
- REST schema — defined in `backend/app/gateway/`.
Define and freeze these before any parallel fan-out.

## Boundary invariants (executable contracts, not comments)
- **R1** No green-zone module imports/connects to the vault.
- **R2** De-pseudonymization lives in exactly ONE function, called only by the UI
  render endpoint, and every call is audited.
- **R3** Logs and stored transcripts contain ONLY masked text.
- **R4** Customer text never mutates wiki files (wiki read-only at runtime).
