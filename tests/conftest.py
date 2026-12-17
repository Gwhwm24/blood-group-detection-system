from __future__ import annotations

from dataclasses import replace

import pytest

from src.config import DEFAULT_SETTINGS, Settings


@pytest.fixture
def settings(tmp_path) -> Settings:
    configured = replace(DEFAULT_SETTINGS, project_root=tmp_path)
    configured.ensure_directories()
    return configured

