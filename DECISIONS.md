# Decisions Log

One line per (C)-type defensive design decision taken autonomously during the build.

- **[P0]** Build in the existing project root (not a nested `secure-cs-copilot/`) to
  avoid double-nesting; repo layout from the spec is honored under `backend/`,
  `brain/`, `frontend/`.
- **[P0]** Use Python 3.12 (anaconda) instead of the system's 3.14, because
  Presidio/spaCy wheels target ≤3.12. Most stable = most defensive.
- **[P0]** Boundary invariants R1–R4 implemented as *static-analysis* tests (AST +
  source grep) so they hold without importing red-zone code into the green zone.
- **[P1]** Token allocation + the deterministic "same surface = same token" map
  live INSIDE the vault (red zone), keyed by an HMAC-of-surface index, so plaintext
  PII is never stored or indexed outside the encrypted column.
- **[P1]** PERSON spans are filtered to title-cased alphabetic surfaces before
  overlap resolution. The English NER over-tags lowercase Turkish nouns; dropping
  them is fail-safe (over-rejecting costs only name recall, never PII safety) and
  prevents a spurious PERSON span from shadowing a real EMAIL/PHONE.
- **[P1]** Demo-level Turkish PERSON-name recall accepted and documented: spaCy has
  no official Turkish NER model, so an English model is used. Checksum/format types
  (TCKN/IBAN/CARD/PHONE/EMAIL) are gated at ≥0.99; PERSON is reported, not gated.
- **[P2]** No `from __future__ import annotations` in FastAPI route modules:
  stringified annotations get resolved against slowapi's wrapper globals, silently
  turning the request body into a query param (422). Caught by gateway tests.
- **[P2]** Agent (representative) messages also pass through masking before storage,
  so a rep pasting raw PII can't contaminate the green-zone transcript.
- **[P2]** Demo auth model: single implicit operator; conversation ids are
  unguessable UUIDv4 capability tokens + per-message IDOR ownership checks + strict
  CORS. A real login/role model is listed as a prod upgrade in PROJECT_REPORT.
