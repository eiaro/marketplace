"""Read-only Lectronz API v1 adapter (Phase 0: connectivity probe only).

Runtime-verified on 2026-12-03 without credentials: https://lectronz.com/api/v1/ requires
Bearer authentication and reports errors as
{"errors": [{"status": 401, "title": "Unauthorized", "detail": "Bearer authentication failed"}]}.
Everything else is documented only by the reference plugin; see capabilities.py.
"""

from __future__ import annotations

from typing import Any

import httpx

from marketplace.adapters.http import HttpOptions, ReadOnlyHttpClient
from marketplace.adapters.parsing import LenientModel, parse_model
from marketplace.adapters.providers.lectronz.capabilities import LECTRONZ_V1
from marketplace.application.ports import ProviderProbeResult
from marketplace.domain.capabilities import CapabilityMatrix
from marketplace.domain.errors import ContractError

SYSTEM = "lectronz"
BASE_URL = "https://lectronz.com/api/v1/"


class _ProductPage(LenientModel):
    products: list[dict[str, Any]]


class _OrderPage(LenientModel):
    orders: list[dict[str, Any]]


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

    def _get_page(self, path: str) -> Any:
        payload = self._http.get_json(path, params={"offset": 0, "limit": 1})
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
