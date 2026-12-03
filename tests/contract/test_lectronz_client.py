"""Contract tests for the read-only Lectronz adapter.

The 401 fixture is an observed response; page fixtures are synthetic (see fixtures/README.md).
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from marketplace.adapters.http import HttpOptions
from marketplace.adapters.providers.lectronz.client import LectronzReader
from marketplace.domain.errors import ContractError, IntegrationError
from tests.conftest import load_fixture


def reader_for(
    http_options: HttpOptions, routes: dict[str, tuple[int, Any]]
) -> tuple[LectronzReader, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = routes.get(request.url.path, (404, {}))
        return httpx.Response(status, json=body)

    reader = LectronzReader(
        store_id="lectronz-main",
        token="lz-token",
        options=http_options,
        transport=httpx.MockTransport(handler),
    )
    return reader, seen


OK_ROUTES = {
    "/api/v1/products": (200, load_fixture("lectronz/products_page.json")),
    "/api/v1/orders": (200, load_fixture("lectronz/orders_page.json")),
}


def test_probe_reads_one_page_with_bearer_auth(http_options: HttpOptions) -> None:
    reader, seen = reader_for(http_options, OK_ROUTES)
    result = reader.probe()
    assert (result.listings_on_first_page, result.orders_on_first_page) == (1, 0)
    assert [r.method for r in seen] == ["GET", "GET"]
    assert all(r.headers["Authorization"] == "Bearer lz-token" for r in seen)
    assert all(r.url.host == "lectronz.com" and r.url.scheme == "https" for r in seen)
    assert seen[0].url.params["limit"] == "1"
    assert seen[0].url.params["offset"] == "0"


def test_observed_401_is_an_unretried_authentication_failure(http_options: HttpOptions) -> None:
    reader, seen = reader_for(
        http_options, {"/api/v1/products": (401, load_fixture("lectronz/error_401.json"))}
    )
    with pytest.raises(IntegrationError) as info:
        reader.probe()
    assert info.value.is_authentication_failure
    assert "lz-token" not in str(info.value)
    assert len(seen) == 1


@pytest.mark.parametrize(
    "products_body",
    [{"items": []}, {"products": None}, [], {"errors": [{"status": 500, "title": "x"}]}],
    ids=["wrong-envelope", "null-list", "bare-list", "error-envelope-with-200"],
)
def test_unexpected_envelopes_are_contract_errors(
    http_options: HttpOptions, products_body: Any
) -> None:
    routes = {**OK_ROUTES, "/api/v1/products": (200, products_body)}
    reader, _ = reader_for(http_options, routes)
    with pytest.raises(ContractError):
        reader.probe()


def test_capabilities_are_attached(http_options: HttpOptions) -> None:
    reader, _ = reader_for(http_options, OK_ROUTES)
    assert reader.capabilities.provider == "lectronz"
    assert reader.provider == "lectronz"
    assert reader.store_id == "lectronz-main"


def test_observed_400_for_oversized_limit_is_permanent(http_options: HttpOptions) -> None:
    reader, seen = reader_for(
        http_options, {"/api/v1/products": (400, load_fixture("lectronz/error_400_limit.json"))}
    )
    with pytest.raises(IntegrationError) as info:
        reader.probe()
    assert info.value.status_code == 400
    assert not info.value.is_authentication_failure
    assert len(seen) == 1


def test_sanitized_real_product_page_has_observed_shape() -> None:
    page = load_fixture("lectronz/products_page.json")
    assert set(page) == {"limit", "offset", "total_count", "products"}
    product = page["products"][0]
    # Observed 2026-12-03: fields unknown to the reference plugin, nullable published_at,
    # links present but empty; thumbnail/oshwa_uid absent.
    assert {"merchant_pid", "non_standardised_manufacturer_pid"} <= set(product)
    assert product["published_at"] is None
    assert product["links"] == {}
    assert "thumbnail" not in product
