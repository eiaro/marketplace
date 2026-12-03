from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from marketplace.adapters.http import HttpOptions, ReadOnlyHttpClient
from marketplace.domain.errors import ContractError, ErrorClass, IntegrationError

Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler, options: HttpOptions, sleeps: list[float]) -> ReadOnlyHttpClient:
    return ReadOnlyHttpClient(
        system="test",
        base_url="https://api.example.test/",
        headers={"Authorization": "Token t"},
        options=options,
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
        jitter=lambda: 1.0,
    )


def sequence(*responses: httpx.Response | Exception) -> tuple[Handler, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return handler, seen


def test_success_sends_headers_and_params(http_options: HttpOptions) -> None:
    handler, seen = sequence(httpx.Response(200, json={"ok": True}))
    client = make_client(handler, http_options, [])
    assert client.get_json("things", params={"limit": 1}) == {"ok": True}
    request = seen[0]
    assert request.method == "GET"
    assert str(request.url) == "https://api.example.test/things?limit=1"
    assert request.headers["Authorization"] == "Token t"
    assert request.headers["User-Agent"].startswith("inventree-marketplace-integration/")


def test_transient_errors_are_retried_with_backoff(http_options: HttpOptions) -> None:
    handler, seen = sequence(
        httpx.Response(503),
        httpx.ConnectError("boom"),
        httpx.Response(200, json=[]),
    )
    sleeps: list[float] = []
    assert make_client(handler, http_options, sleeps).get_json("x") == []
    assert len(seen) == 3
    assert sleeps == [0.01, 0.02]  # exponential, full jitter fixed at 1.0


def test_retry_after_is_respected_and_capped(http_options: HttpOptions) -> None:
    handler, _ = sequence(
        httpx.Response(429, headers={"Retry-After": "3"}),
        httpx.Response(429, headers={"Retry-After": "100000"}),
        httpx.Response(200, json={}),
    )
    sleeps: list[float] = []
    make_client(handler, http_options, sleeps).get_json("x")
    assert sleeps == [3.0, http_options.retry.max_retry_after_seconds]


def test_retries_are_bounded(http_options: HttpOptions) -> None:
    handler, seen = sequence(*(httpx.Response(502) for _ in range(5)))
    with pytest.raises(IntegrationError) as info:
        make_client(handler, http_options, []).get_json("x")
    assert info.value.error_class is ErrorClass.TRANSIENT
    assert len(seen) == http_options.retry.max_attempts


@pytest.mark.parametrize("status", [401, 403])
def test_authentication_failures_are_not_retried(http_options: HttpOptions, status: int) -> None:
    handler, seen = sequence(httpx.Response(status), httpx.Response(200, json={}))
    with pytest.raises(IntegrationError) as info:
        make_client(handler, http_options, []).get_json("x")
    assert len(seen) == 1
    assert info.value.is_authentication_failure
    assert info.value.error_class is ErrorClass.PERMANENT


def test_conflict_and_permanent_errors_are_not_retried(http_options: HttpOptions) -> None:
    for status, expected in ((409, ErrorClass.CONFLICT), (404, ErrorClass.PERMANENT)):
        handler, seen = sequence(httpx.Response(status), httpx.Response(200, json={}))
        with pytest.raises(IntegrationError) as info:
            make_client(handler, http_options, []).get_json("x")
        assert info.value.error_class is expected
        assert len(seen) == 1


def test_redirects_are_not_followed(http_options: HttpOptions) -> None:
    handler, seen = sequence(
        httpx.Response(302, headers={"Location": "https://elsewhere.test/steal"}),
    )
    with pytest.raises(IntegrationError, match="redirect"):
        make_client(handler, http_options, []).get_json("x")
    assert len(seen) == 1


def test_non_json_body_is_a_contract_error(http_options: HttpOptions) -> None:
    handler, _ = sequence(httpx.Response(200, text="<html>login</html>"))
    with pytest.raises(ContractError):
        make_client(handler, http_options, []).get_json("x")


def test_timeouts_are_transient(http_options: HttpOptions) -> None:
    handler, seen = sequence(*(httpx.ReadTimeout("slow") for _ in range(3)))
    with pytest.raises(IntegrationError, match="timed out") as info:
        make_client(handler, http_options, []).get_json("x")
    assert info.value.error_class is ErrorClass.TRANSIENT
    assert len(seen) == 3


def test_client_exposes_no_write_methods() -> None:
    public = {name for name in dir(ReadOnlyHttpClient) if not name.startswith("_")}
    assert public == {"get_json", "close"}


def test_json_numbers_with_fractions_become_decimal(http_options: HttpOptions) -> None:
    from decimal import Decimal

    handler, _ = sequence(httpx.Response(200, text='{"price": 0.1, "n": 3, "big": 1e2}'))
    body = make_client(handler, http_options, []).get_json("x")
    assert body == {"price": Decimal("0.1"), "n": 3, "big": Decimal("1E+2")}
    assert isinstance(body["n"], int)
