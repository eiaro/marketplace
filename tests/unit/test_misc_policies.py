from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest

from marketplace.adapters.http import classify_status, parse_retry_after
from marketplace.application.compatibility import Compatibility, assess_api_version
from marketplace.domain.errors import ErrorClass
from marketplace.runtime.logging import RedactingFilter, redact


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        (570, Compatibility.VERIFIED),
        (590, Compatibility.UNVERIFIED_NEWER),
        (569, Compatibility.UNSUPPORTED_OLDER),
    ],
)
def test_api_version_assessment(version: int, expected: Compatibility) -> None:
    assert assess_api_version(version) is expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (500, ErrorClass.TRANSIENT),
        (503, ErrorClass.TRANSIENT),
        (429, ErrorClass.TRANSIENT),
        (409, ErrorClass.CONFLICT),
        (404, ErrorClass.PERMANENT),
        (401, ErrorClass.PERMANENT),
        (400, ErrorClass.PERMANENT),
    ],
)
def test_status_classification(status: int, expected: ErrorClass) -> None:
    assert classify_status(status) is expected


def test_retry_after_parsing() -> None:
    assert parse_retry_after("7") == 7.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("soon") is None
    # HTTP-date form, relative to a fixed "now".
    assert (
        parse_retry_after(
            "Thu, 03 Dec 2026 12:00:10 GMT",
            now=datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC).timestamp(),
        )
        == 10.0
    )


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Token abcdefgh12345678",
        "Authorization: Bearer abcdefgh12345678",
        "header bearer abcdefgh12345678 sent",
        "GET /x?token=abcdefgh12345678&limit=1",
    ],
)
def test_redaction_patterns(text: str) -> None:
    assert "abcdefgh12345678" not in redact(text)


def test_redaction_of_known_secret_values() -> None:
    assert redact("value=xyz-secret here", ["xyz-secret"]) == "value=[REDACTED] here"


def test_redacting_filter_rewrites_log_records() -> None:
    record = logging.LogRecord(
        "t", logging.INFO, __file__, 1, "token is %s", ("mysecretvalue",), None
    )
    RedactingFilter(["mysecretvalue"]).filter(record)
    assert record.getMessage() == "token is [REDACTED]"
