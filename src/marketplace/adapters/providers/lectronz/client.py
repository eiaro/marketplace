"""Read-only Lectronz API v1 adapter.

Runtime-verified on 2026-12-03 (docs/api/lectronz.md):
- Bearer authentication; errors as {"errors": [{"status", "title", "detail"}]}.
- GET products / orders -> {"limit", "offset", "total_count", "<items>": [...]}.
- offset/limit pagination; default limit 20, maximum 150 (HTTP 400 above).
- Product fields as modelled in _Product. Product options were not present in the observed
  data; their model follows the reference plugin and is unverified.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import httpx
from pydantic import Field, StrictInt, StrictStr

from marketplace.adapters.http import HttpOptions, ReadOnlyHttpClient
from marketplace.adapters.parsing import LenientModel, parse_model
from marketplace.adapters.providers.lectronz.capabilities import LECTRONZ_V1
from marketplace.application.ports import ListingReadResult, ProviderProbeResult
from marketplace.domain.capabilities import CapabilityMatrix
from marketplace.domain.errors import ContractError, ErrorClass, IntegrationError
from marketplace.domain.listings import ExternalRef, Listing, ListingVariant, Money

SYSTEM = "lectronz"
BASE_URL = "https://lectronz.com/api/v1/"
MAX_PAGE_SIZE = 150  # verified 2026-12-03
LISTING_PAGE_SIZE = 100  # below the verified maximum
MAX_LISTING_PAGES = 200  # bound: 20 000 listings per store


class _ProductPage(LenientModel):
    products: list[dict[str, Any]]


class _OrderPage(LenientModel):
    orders: list[dict[str, Any]]


class _Choice(LenientModel):
    id: StrictInt
    name: StrictStr
    sku: StrictStr | None = None
    stock_available: StrictInt | None = None


class _Option(LenientModel):
    id: StrictInt
    name: StrictStr
    choices: list[_Choice] = Field(default_factory=list)


class _Product(LenientModel):
    id: StrictInt
    title: StrictStr
    status: StrictStr
    price: Decimal
    currency: StrictStr = Field(pattern=r"^[A-Z]{3}$")
    stock_available: StrictInt
    sku: StrictStr | None = None
    product_options: list[_Option] = Field(default_factory=list)


class _ProductListPage(LenientModel):
    limit: StrictInt
    offset: StrictInt
    total_count: StrictInt = Field(ge=0)
    products: list[_Product]


class LectronzReader:
    def __init__(
        self,
        *,
        store_id: str,
        token: str,
        options: HttpOptions,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._store_id = store_id
        self._http = ReadOnlyHttpClient(
            system=SYSTEM,
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {token}"},
            options=options,
            transport=transport,
        )

    @property
    def provider(self) -> str:
        return SYSTEM

    @property
    def store_id(self) -> str:
        return self._store_id

    @property
    def capabilities(self) -> CapabilityMatrix:
        return LECTRONZ_V1

    def close(self) -> None:
        self._http.close()

    def _get_page(self, path: str, *, offset: int = 0, limit: int = 1) -> Any:
        if not 0 <= limit <= MAX_PAGE_SIZE or offset < 0:
            raise ValueError(f"invalid page request offset={offset} limit={limit}")
        payload = self._http.get_json(path, params={"offset": offset, "limit": limit})
        if isinstance(payload, dict) and "errors" in payload:
            # Observed error envelope; a 2xx with errors is treated as a contract violation.
            raise ContractError(f"GET {path} returned an error envelope", system=SYSTEM)
        return payload

    def probe(self) -> ProviderProbeResult:
        """Read one page of products and orders; only counts are kept (orders contain PII)."""
        products = parse_model(
            _ProductPage, self._get_page("products"), what="product list", system=SYSTEM
        )
        orders = parse_model(_OrderPage, self._get_page("orders"), what="order list", system=SYSTEM)
        return ProviderProbeResult(
            listings_on_first_page=len(products.products),
            orders_on_first_page=len(orders.orders),
        )

    def _ref(self, resource: str, external_id: str) -> ExternalRef:
        return ExternalRef(SYSTEM, self._store_id, resource, external_id)

    def _to_listing(self, product: _Product) -> Listing:
        variants = tuple(
            ListingVariant(
                # Choice ids are scoped by product id: global uniqueness is not verified.
                ref=self._ref("product_option_choice", f"{product.id}.{choice.id}"),
                option_name=option.name,
                choice_name=choice.name,
                sku=choice.sku,
                stock_available=choice.stock_available,
            )
            for option in product.product_options
            for choice in option.choices
        )
        return Listing(
            ref=self._ref("product", str(product.id)),
            title=product.title,
            status=product.status,
            sku=product.sku or None,
            price=Money(product.price, product.currency),
            stock_available=product.stock_available,
            variants=variants,
        )

    def list_listings(self) -> ListingReadResult:
        """Read all products with bounded offset pagination.

        The listing set can change while it is being read (offset pagination over a mutable
        list). Changes in total_count and duplicate ids are reported as warnings; the caller
        should re-run for an exact snapshot.
        """
        listings: dict[int, Listing] = {}
        warnings: list[str] = []
        offset = 0
        first_total: int | None = None
        for _ in range(MAX_LISTING_PAGES):
            page = parse_model(
                _ProductListPage,
                self._get_page("products", offset=offset, limit=LISTING_PAGE_SIZE),
                what="product list",
                system=SYSTEM,
            )
            if page.offset != offset:
                raise ContractError(
                    f"product list returned offset {page.offset}, requested {offset}",
                    system=SYSTEM,
                )
            if len(page.products) > LISTING_PAGE_SIZE:
                raise ContractError(
                    "product list returned more items than requested", system=SYSTEM
                )
            if first_total is None:
                first_total = page.total_count
            elif page.total_count != first_total and not any("total_count" in w for w in warnings):
                warnings.append(
                    f"total_count changed from {first_total} to {page.total_count} while "
                    "reading; the result may be incomplete — re-run for a consistent view"
                )
            for product in page.products:
                if product.id in listings:
                    warnings.append(f"product {product.id} appeared on more than one page")
                listings[product.id] = self._to_listing(product)
            offset += len(page.products)
            if not page.products and offset < page.total_count:
                warnings.append(
                    f"empty page at offset {offset} although total_count is {page.total_count}; "
                    "the result may be incomplete"
                )
            if not page.products or offset >= page.total_count:
                break
        else:
            raise IntegrationError(
                f"product list exceeded {MAX_LISTING_PAGES} pages of {LISTING_PAGE_SIZE}; "
                "stopping to stay bounded",
                error_class=ErrorClass.PERMANENT,
                system=SYSTEM,
            )
        return ListingReadResult(
            listings=tuple(listings[key] for key in sorted(listings)),
            warnings=tuple(warnings),
        )

    def get_listing(self, listing_id: str) -> Listing | None:
        """GET products/{id} (api_docs/products). Returns None on HTTP 404."""
        if not listing_id.isdigit():
            raise ValueError("Lectronz product ids are positive integers")
        path = f"products/{int(listing_id)}"
        try:
            payload = self._http.get_json(path)
        except IntegrationError as error:
            if error.status_code == 404:
                return None
            raise
        if isinstance(payload, dict) and "errors" in payload:
            raise ContractError(f"GET {path} returned an error envelope", system=SYSTEM)
        product = parse_model(_Product, payload, what="product", system=SYSTEM)
        if str(product.id) != str(int(listing_id)):
            raise ContractError(
                f"requested product {listing_id} but received {product.id}", system=SYSTEM
            )
        return self._to_listing(product)
