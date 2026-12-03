"""Lectronz API v1 capability matrix. Keep in sync with docs/api/lectronz.md.

Evidence, in order of strength (all 2026-12-03):
(a) read-only runtime probes, unauthenticated and with the owner's store token (2026-12-03;
the store had one draft product and no orders), and (b) the MIT-licensed reference plugin
30350n/inventree_lectronz at commit d127b7c43f2ee053bc0a81200116fd992a087ba0, superseded where
(c) the official API reference https://lectronz.com/api_docs ("Version 1", self-described as
work in progress and not guaranteed complete or accurate) says otherwise.
UNSUPPORTED means the official reference explicitly limits or omits the capability.
SUPPORTED_VERIFIED is used only for behaviour observed with an authenticated account.
"""

from __future__ import annotations

from datetime import date

from marketplace.domain.capabilities import (
    Capability,
    CapabilityMatrix,
    CapabilityState,
    Feature,
)

_CHECKED = date(2026, 12, 3)
_REF = "reference plugin inventree_lectronz@d127b7c (lectronz_v1.py)"
_RUN = "runtime, authenticated 2026-12-03"
_DOCS = "api_docs"
UNSUPPORTED = CapabilityState.UNSUPPORTED
VERIFIED = CapabilityState.SUPPORTED_VERIFIED
DOC = CapabilityState.DOCUMENTED_UNVERIFIED
UNKNOWN = CapabilityState.UNKNOWN

LECTRONZ_V1 = CapabilityMatrix(
    provider="lectronz",
    api_version="v1",
    capabilities=(
        Capability(
            Feature.LIST_LISTINGS,
            VERIFIED,
            f"{_RUN}: GET products -> {{limit, offset, total_count, products[]}}",
            _CHECKED,
            notes="Observed fields beyond the reference model: merchant_pid, "
            "non_standardised_manufacturer_pid. published_at may be null (draft).",
        ),
        Capability(
            Feature.LIST_ORDERS,
            DOC,
            f"{_DOCS}/orders: GET orders?limit=&offset=&status=, sorted oldest to newest; "
            f"{_RUN}: envelope {{limit, offset, total_count, orders[]}}",
            _CHECKED,
            notes="Order and item fields are documented but unobserved (no orders yet). "
            "status filter values: payment_success, fulfilled, refunded.",
        ),
        Capability(Feature.GET_ORDER, DOC, f"{_DOCS}/orders: GET orders/{{id}}", _CHECKED),
        Capability(
            Feature.GET_INVENTORY,
            VERIFIED,
            f"{_RUN}: product.stock_available (integer)",
            _CHECKED,
            notes="Documented as number: 'excluding further restrictions due to selected options'.",
        ),
        Capability(
            Feature.PAGINATION,
            VERIFIED,
            f"{_RUN}: offset/limit with total_count; default limit 20, maximum 150 "
            "(HTTP 400 above), negative offset is HTTP 400",
            _CHECKED,
            notes="api_docs: orders are sorted oldest to newest (new orders append); "
            "product sort order is not documented; limit=0 returns only total_count.",
        ),
        Capability(
            Feature.STABLE_LISTING_IDS,
            DOC,
            f"{_DOCS}/products: id 'Unique identifier of the product'; {_RUN}: integer",
            _CHECKED,
        ),
        Capability(
            Feature.STABLE_VARIANT_IDS,
            DOC,
            f"{_DOCS}/products: product_options[].choices[].id 'Unique identifier'",
            _CHECKED,
            notes="Order items carry only option name/choice strings, not choice ids, so "
            "mapping order lines to variants relies on display text.",
        ),
        Capability(
            Feature.STABLE_ORDER_LINE_IDS,
            UNSUPPORTED,
            f"{_DOCS}/orders: item object has no id (product_id + position only)",
            _CHECKED,
            notes="A deterministic fallback line key is required (AGENTS.md section 8).",
        ),
        Capability(
            Feature.INCREMENTAL_ORDER_RETRIEVAL,
            UNSUPPORTED,
            f"{_DOCS}/orders: no created/updated-since filter or sort parameter",
            _CHECKED,
            notes="Oldest-first ordering allows an offset checkpoint for new orders; status "
            "changes on older orders need periodic re-reads (e.g. status filter).",
        ),
        Capability(
            Feature.VARIANT_STOCK,
            DOC,
            f"{_DOCS}/product_option_choices: optional stock_available; null = unlimited",
            _CHECKED,
        ),
        Capability(
            Feature.REFUND_STATUS,
            DOC,
            f"{_DOCS}/orders: status 'refunded' = fully refunded",
            _CHECKED,
            notes="No partial refund representation is documented.",
        ),
        Capability(Feature.CANCELLATION_STATUS, UNKNOWN, f"{_DOCS}: not documented", _CHECKED),
        Capability(Feature.WEBHOOKS, UNKNOWN, f"{_DOCS}: not documented", _CHECKED),
        Capability(
            Feature.RATE_LIMIT_HEADERS,
            UNKNOWN,
            f"{_DOCS}: not documented; {_RUN}: no rate-limit or Retry-After headers seen",
            _CHECKED,
            notes="Docs recommend limit=50 or less per request.",
        ),
        Capability(
            Feature.SET_INVENTORY,
            DOC,
            f"{_DOCS}: PATCH products/{{id}} and PATCH product_option_choices/{{id}} with "
            "JSON {stock_available}; response is the updated object",
            _CHECKED,
            notes="The only writable product field. Not implemented; idempotency and "
            "concurrency semantics undocumented.",
        ),
        Capability(
            Feature.FULFILL_SHIPMENT,
            DOC,
            f"{_DOCS}/orders: PATCH orders/{{id}}, JSON body {{status: 'fulfilled', "
            "tracking_code, tracking_url}",
            _CHECKED,
            notes="tracking_code/tracking_url required when shipping_is_tracked. Response "
            "body and idempotency undocumented. The reference plugin uses query parameters "
            "instead. Not implemented.",
        ),
        Capability(Feature.PARTIAL_FULFILLMENT, UNKNOWN, f"{_DOCS}: not documented", _CHECKED),
        Capability(
            Feature.TRACKING,
            DOC,
            f"{_DOCS}/orders: tracking_code, tracking_url; shipping_is_tracked flag",
            _CHECKED,
        ),
        Capability(
            Feature.PUBLISH_LISTING,
            UNSUPPORTED,
            f"{_DOCS}/products: no create endpoint documented",
            _CHECKED,
        ),
        Capability(
            Feature.UPDATE_PRICE,
            UNSUPPORTED,
            f"{_DOCS}/products: PATCH is 'limited to updating ... stock_available'",
            _CHECKED,
        ),
    ),
)
