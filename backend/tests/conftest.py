"""Shared fixtures. Ensures a VAULT_KEY exists for crypto tests and provides an
isolated MaskingEngine backed by a throwaway vault DB."""

from __future__ import annotations

import os

import pytest

# A deterministic 32-byte test key. NEVER a production key — tests only.
os.environ.setdefault("VAULT_KEY", "00" * 32)
os.environ.setdefault("MOCK_MODE", "true")


@pytest.fixture
def vault(tmp_path):
    from app.vault.store import VaultStore

    return VaultStore(db_url=f"sqlite:///{tmp_path / 'vault_test.db'}")


@pytest.fixture
def engine(vault):
    from app.masking.engine import MaskingEngine

    return MaskingEngine(vault=vault)
