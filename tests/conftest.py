from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from marketplace.adapters.http import HttpOptions
from marketplace.config.settings import RetrySettings, TimeoutSettings

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(relative: str) -> Any:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


@pytest.fixture
def http_options() -> HttpOptions:
    return HttpOptions(
        timeouts=TimeoutSettings(connect=1, read=1),
        retry=RetrySettings(max_attempts=3, backoff_base_seconds=0.01, backoff_max_seconds=0.05),
    )
