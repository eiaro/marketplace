"""Single-object lookups used by `mapping add`: InvenTree part and Lectronz product."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from marketplace.adapters.http import HttpOptions
from marketplace.adapters.inventree.client import InvenTreeClient
from marketplace.adapters.providers.lectronz.client import LectronzReader
from marketplace.domain.errors import ContractError, IntegrationError
from tests.conftest import load_fixture

PART = load_fixture("inventree/part_570.json")
PRODUCT = load_fixture("lectronz/products_page.json")["products"][0]


def transport(routes: dict[str, tuple[int, Any]], seen: list[httpx.Request]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = routes.get(request.url.path, (404, {"errors": [{"status": 404}]}))
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


def inventree(http_options: HttpOptions, routes: dict[str, tuple[int, Any]]) -> InvenTreeClient:
    return InvenTreeClient(
        base_url="https://i.example",
        token="t",
        options=http_options,
        transport=transport(routes, []),
    )


def lectronz(
    http_options: HttpOptions, routes: dict[str, tuple[int, Any]], seen: list[httpx.Request]
) -> LectronzReader:
    return LectronzReader(
        store_id="main", token="t", options=http_options, transport=transport(routes, seen)
    )


def test_get_part(http_options: HttpOptions) -> None:
    part = inventree(http_options, {"/api/part/123/": (200, PART)}).get_part(123)
    assert part is not None
    assert (part.pk, part.full_name, part.ipn, part.active, part.salable) == (
        123,
        "AT90S1200-4SI",
        "IC-0001",
        True,
        True,
    )
    assert part.units is None  # empty string means no unit


def test_get_part_missing_returns_none(http_options: HttpOptions) -> None:
    assert inventree(http_options, {}).get_part(5) is None


def test_get_part_rejects_mismatch_and_bad_ids(http_options: HttpOptions) -> None:
    with pytest.raises(ContractError, match="received 123"):
        inventree(http_options, {"/api/part/7/": (200, PART)}).get_part(7)
    with pytest.raises(ValueError, match="positive"):
        inventree(http_options, {}).get_part(0)


def test_get_part_other_errors_propagate(http_options: HttpOptions) -> None:
    with pytest.raises(IntegrationError) as info:
        inventree(http_options, {"/api/part/1/": (403, {})}).get_part(1)
    assert info.value.is_authentication_failure


def test_get_listing(http_options: HttpOptions) -> None:
    seen: list[httpx.Request] = []
    listing = lectronz(http_options, {"/api/v1/products/1001": (200, PRODUCT)}, seen).get_listing(
        "1001"
    )
    assert listing is not None
    assert str(listing.ref) == "lectronz:main:product:1001"
    assert [r.method for r in seen] == ["GET"]


def test_get_listing_missing_and_invalid(http_options: HttpOptions) -> None:
    seen: list[httpx.Request] = []
    reader = lectronz(http_options, {"/api/v1/products/9": (200, PRODUCT)}, seen)
    assert reader.get_listing("5") is None
    with pytest.raises(ContractError, match="received 1001"):
        reader.get_listing("9")
    for bad in ("", "-1", "1/../orders", "12a"):
        with pytest.raises(ValueError, match="positive integers"):
            reader.get_listing(bad)
