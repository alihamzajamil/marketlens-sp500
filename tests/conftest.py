from __future__ import annotations

import pytest

from marketlens.config import Settings, load_settings


@pytest.fixture(scope="session")
def settings() -> Settings:
    # The real config: the synthetic snapshot must satisfy the same source list.
    return load_settings()
