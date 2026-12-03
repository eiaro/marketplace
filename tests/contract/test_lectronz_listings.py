"""Listing pagination and parsing against the verified Lectronz list contract."""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

import httpx
import pytest

from marketplace.adapters.http import HttpOptions
from marketplace.adapters.providers.lectronz import client as lectronz
from marketplace.adapters.providers.lectronz.client import LectronzReader
from marketplace.domain.errors import ContractError, IntegrationError
from tests.conftest import load_fixture

REAL_PRODUCT = load_fixture("lectronz/products_page.json")["products"][0]


def product(pid: int, **changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = copy.deepcopy(REAL_PRODUCT)
    data["id"] = pid
    data.update(changes)
    return data


def catalogue_server(
    products: list[dict[str, Any]], total: int | None = None, offset_shift: int = 0
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        offset = int(request.url.params["offset"])
        limit = int(request.url.params["limit"])
        body = {
            "limit": limit,
            "offset": offset + offset_shift,
            "total_count": len(products) if total is None else total,
            "products": products[offset : offset + limit],
        }
        return httpx.Response(200, json=body)

    return httpx.MockTransport(handler), seen


def reader(http_options: HttpOptions, transport: httpx.MockTransport) -> LectronzReader:
    return LectronzReader(store_id="main", token="t", options=http_options, transport=transport)


def test_reads_all_pages_with_bounded_page_size(http_options: HttpOptions) -> None:
    transport, seen = catalogue_server([product(i) for i in range(1, 251)])
    result = reader(http_options, transport).list_listings()
    assert len(result.listings) == 250
    assert not result.warnings
    assert [r.url.params["offset"] for r in seen] == ["0", "100", "200"]
    assert {r.url.params["limit"] for r in seen} == {str(lectronz.LISTING_PAGE_SIZE)}
    assert lectronz.LISTING_PAGE_SIZE <= lectronz.MAX_PAGE_SIZE
    assert {r.method for r in seen} == {"GET"}


def test_listing_values_are_scoped_and_exact(http_options: HttpOptions) -> None:
    raw = (
        '{"limit":100,"offset":0,"total_count":1,"products":[{"id":7,"title":"Five-pack",'
        '"status":"active","price":0.1,"currency":"USD","stock_available":3,"sku":"",'
        '"surprise":"ignored"}]}'
    )
    exact = httpx.MockTransport(lambda request: httpx.Response(200, text=raw))
    (listing,) = reader(http_options, exact).list_listings().listings
    assert str(listing.ref) == "lectronz:main:product:7"
    assert listing.price.amount == Decimal("0.1")  # exact, not 0.1000000000000000055...
    assert listing.price.currency == "USD"
    assert listing.sku is None  # an empty SKU is not an identity
    assert listing.variants == ()


def test_product_options_become_scoped_variants(http_options: HttpOptions) -> None:
    options = [
        {
            "id": 3,
            "name": "Pack size",
            "explanation": "",
            "choices": [
                {"id": 11, "name": "1 pc", "price": 0, "sku": "X-1", "weight": 1},
                {"id": 12, "name": "5 pcs", "price": 2.5, "stock_available": 4, "weight": 5},
            ],
        }
    ]
    transport, _ = catalogue_server([product(9, product_options=options)])
    (listing,) = reader(http_options, transport).list_listings().listings
    assert [str(v.ref) for v in listing.variants] == [
        "lectronz:main:product_option_choice:9.11",
        "lectronz:main:product_option_choice:9.12",
    ]
    assert listing.variants[1].stock_available == 4
    assert listing.variants[0].sku == "X-1"


@pytest.mark.parametrize(
    "broken",
    [
        {"stock_available": None},
        {"price": "free"},
        {"currency": "euro"},
        {"id": "7"},
    ],
    ids=["null-stock", "non-numeric-price", "bad-currency", "string-id"],
)
def test_critical_field_violations_are_rejected(
    http_options: HttpOptions, broken: dict[str, Any]
) -> None:
    transport, _ = catalogue_server([product(1, **broken)])
    with pytest.raises(ContractError):
        reader(http_options, transport).list_listings()


def test_missing_critical_field_is_rejected(http_options: HttpOptions) -> None:
    item = product(1)
    del item["stock_available"]
    transport, _ = catalogue_server([item])
    with pytest.raises(ContractError, match="stock_available"):
        reader(http_options, transport).list_listings()


def test_offset_mismatch_is_a_contract_error(http_options: HttpOptions) -> None:
    transport, _ = catalogue_server([product(1)], offset_shift=5)
    with pytest.raises(ContractError, match="offset"):
        reader(http_options, transport).list_listings()


def test_changing_total_count_is_reported(http_options: HttpOptions) -> None:
    products = [product(i) for i in range(1, 151)]
    totals = iter([150, 151])
    seen = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        seen += 1
        offset = int(request.url.params["offset"])
        return httpx.Response(
            200,
            json={
                "limit": 100,
                "offset": offset,
                "total_count": next(totals, 151),
                "products": products[offset : offset + 100],
            },
        )

    result = reader(http_options, httpx.MockTransport(handler)).list_listings()
    assert len(result.listings) == 150
    assert any("total_count changed" in w for w in result.warnings)


def test_early_empty_page_is_reported(http_options: HttpOptions) -> None:
    transport, _ = catalogue_server([product(1)], total=5)
    result = reader(http_options, transport).list_listings()
    assert len(result.listings) == 1
    assert any("may be incomplete" in w for w in result.warnings)


def test_pagination_is_bounded(http_options: HttpOptions, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lectronz, "MAX_LISTING_PAGES", 2)
    transport, seen = catalogue_server([product(i) for i in range(1, 400)])
    with pytest.raises(IntegrationError, match="exceeded 2 pages"):
        reader(http_options, transport).list_listings()
    assert len(seen) == 2


def test_duplicates_across_pages_are_reported(http_options: HttpOptions) -> None:
    products = [product(i) for i in range(1, 101)] + [product(100)]
    transport, _ = catalogue_server(products)
    result = reader(http_options, transport).list_listings()
    assert len(result.listings) == 100
    assert any("more than one page" in w for w in result.warnings)
