"""Boundary invariants R1-R4 as EXECUTABLE CONTRACTS (written first, red).

These are static-analysis tests over the source tree. They make the architectural
intent enforceable: if a later phase accidentally crosses a zone boundary, one of
these tests goes red. They do NOT import red-zone code into the green zone to
check it — they read source with `ast` and grep, so the act of testing never
itself violates the boundary.

Allowed importers of the vault (red zone):
  - any module under app/masking/   (masking writes ciphertext to the vault)
  - app/vault/                       (the vault package itself)
  - the single re-hydration function in app/gateway/ui_render.py  (R2)
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"

# Modules permitted to touch the vault. Everything else is green zone.
VAULT_ALLOWED_PREFIXES = (
    "app/masking",
    "app/vault",
    "app/gateway/ui_render.py",
)


def _iter_py_files() -> list[Path]:
    return [p for p in APP_DIR.rglob("*.py") if "__pycache__" not in p.parts]


def _rel(path: Path) -> str:
    return path.relative_to(APP_DIR.parent).as_posix()


def _is_vault_allowed(rel_path: str) -> bool:
    return any(rel_path == p or rel_path.startswith(p + "/") or rel_path.startswith(p)
               for p in VAULT_ALLOWED_PREFIXES)


def _imports_vault(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "app.vault" or alias.name.startswith("app.vault."):
                    return True
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == "app.vault" or mod.startswith("app.vault.") or mod.endswith(".vault"):
                return True
            # `from app import vault`
            if mod in ("app", "") and any(a.name == "vault" for a in node.names):
                return True
    return False


# ---- R1: no green-zone module imports/connects to the vault ------------------


def test_r1_only_allowed_modules_import_vault():
    offenders = []
    for path in _iter_py_files():
        rel = _rel(path)
        if _is_vault_allowed(rel):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if _imports_vault(tree):
            offenders.append(rel)
    assert not offenders, f"Green-zone modules import the vault (R1 violated): {offenders}"


def test_r1_no_green_zone_opens_vault_db():
    """Belt-and-suspenders: no green-zone file references vault.db / VAULT_DB_PATH."""
    offenders = []
    for path in _iter_py_files():
        rel = _rel(path)
        if _is_vault_allowed(rel) or rel == "app/config.py":
            continue
        src = path.read_text(encoding="utf-8")
        if "vault.db" in src or "vault_db_url" in src or "VAULT_DB_PATH" in src:
            offenders.append(rel)
    assert not offenders, f"Green-zone modules reference the vault DB (R1): {offenders}"


# ---- R2: exactly ONE de-pseudonymization function, and it audits -------------


def test_r2_single_reveal_function_exists_when_built():
    """The reveal/de-pseudonymize entry point must live only in ui_render.py.

    Until ui_render.py exists (pre-Phase 2) this test is vacuously satisfied; once
    it exists, no OTHER module may define a function whose name implies reveal."""
    reveal_names = re.compile(r"def\s+(reveal|rehydrate|de_?pseudonymi[sz]e|unmask)\w*\s*\(",
                              re.IGNORECASE)
    offenders = []
    for path in _iter_py_files():
        rel = _rel(path)
        if rel == "app/gateway/ui_render.py":
            continue
        src = path.read_text(encoding="utf-8")
        if reveal_names.search(src):
            offenders.append(rel)
    assert not offenders, (
        f"De-pseudonymization defined outside ui_render.py (R2 violated): {offenders}")


def test_r2_reveal_writes_audit():
    """If ui_render.py exists, its reveal path must call the audit log."""
    ui = APP_DIR / "gateway" / "ui_render.py"
    if not ui.exists():
        return  # not built yet — contract is checked once the file lands
    src = ui.read_text(encoding="utf-8")
    assert "audit" in src.lower(), (
        "ui_render.py performs reveal but never references the audit log (R2).")


# ---- R3: logs and stored transcripts contain only masked text ----------------


def test_r3_no_logging_of_raw_text_variables():
    """No logging/print call may receive a variable named raw_text/original_text/
    plaintext/ciphertext-derived plaintext."""
    banned_args = {"raw_text", "original_text", "raw", "plaintext", "revealed_text"}
    log_callables = {"debug", "info", "warning", "error", "critical", "exception", "log"}
    offenders = []
    for path in _iter_py_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            is_log = (
                (isinstance(func, ast.Attribute) and func.attr in log_callables)
                or (isinstance(func, ast.Name) and func.id == "print")
            )
            if not is_log:
                continue
            for arg in node.args:
                if isinstance(arg, ast.Name) and arg.id in banned_args:
                    offenders.append(f"{_rel(path)}: logs `{arg.id}`")
    assert not offenders, f"Raw text reaches a log call (R3 violated): {offenders}"


# ---- R4: customer text never modifies wiki files -----------------------------


def test_r4_no_runtime_write_to_brain_dir():
    """No app module may open a brain/ wiki file in a write mode."""
    write_open = re.compile(r"open\([^)]*['\"][wax]\+?['\"]")
    offenders = []
    for path in _iter_py_files():
        src = path.read_text(encoding="utf-8")
        # Heuristic: a write-mode open in the same statement that mentions brain/wiki.
        for m in write_open.finditer(src):
            window = src[max(0, m.start() - 80): m.end() + 80].lower()
            if "brain" in window or "wiki" in window:
                offenders.append(_rel(path))
    assert not offenders, f"App writes into the wiki at runtime (R4 violated): {offenders}"
