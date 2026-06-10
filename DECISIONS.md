# Decisions Log

One line per (C)-type defensive design decision taken autonomously during the build.

- **[P0]** Build in the existing project root (not a nested `secure-cs-copilot/`) to
  avoid double-nesting; repo layout from the spec is honored under `backend/`,
  `brain/`, `frontend/`.
- **[P0]** Use Python 3.12 (anaconda) instead of the system's 3.14, because
  Presidio/spaCy wheels target ≤3.12. Most stable = most defensive.
- **[P0]** Boundary invariants R1–R4 implemented as *static-analysis* tests (AST +
  source grep) so they hold without importing red-zone code into the green zone.
