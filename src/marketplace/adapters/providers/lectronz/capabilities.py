"""Lectronz API v1 capability matrix. Keep in sync with docs/api/lectronz.md.

Official Lectronz API documentation could not be read on 2026-12-03 (all candidate
documentation URLs answered HTTP 401/404 without credentials). Evidence therefore comes from
(a) unauthenticated runtime probes and (b) the MIT-licensed reference plugin
30350n/inventree_lectronz at commit d127b7c43f2ee053bc0a81200116fd992a087ba0. Nothing here is
SUPPORTED_VERIFIED until checked against an approved account.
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
DOC = CapabilityState.DOCUMENTED_UNVERIFIED
UNKNOWN = CapabilityState.UNKNOWN

LECTRONZ_V1 = CapabilityMatrix(
    provider="lectronz",
    api_version="v1",
    capabilities=(
        Capability(
            Feature.LIST_LISTINGS,
            DOC,
            f"{_REF}: GET products?offset=&limit=, envelope key 'products'",
            _CHECKED,
        ),
        Capability(
            Feature.LIST_ORDERS,
            DOC,
            f"{_REF}: GET orders?offset=&limit=, envelope key 'orders'",
            _CHECKED,
        ),
        Capability(Feature.GET_ORDER, DOC, f"{_REF}: GET orders/{{id}}", _CHECKED),
        Capability(
            Feature.GET_INVENTORY,
            DOC,
            f"{_REF}: product.stock_available (number)",
            _CHECKED,
        ),
        Capability(
            Feature.PAGINATION,
            DOC,
            f"{_REF}: offset/limit, page size 25, stop on short page",
            _CHECKED,
            notes="Maximum page size, sort order and stability under concurrent inserts unknown.",
        ),
        Capability(Feature.STABLE_LISTING_IDS, DOC, f"{_REF}: product.id (integer)", _CHECKED),
        Capability(
            Feature.STABLE_VARIANT_IDS,
            DOC,
            f"{_REF}: product_options[].choices[].id",
            _CHECKED,
            notes="Order items carry only option name/choice strings, not choice ids.",
        ),
        Capability(
            Feature.STABLE_ORDER_LINE_IDS,
            UNKNOWN,
            f"{_REF}: order item model has no id field",
            _CHECKED,
            notes="A deterministic fallback line key will be needed unless docs show an id.",
        ),
        Capability(
            Feature.INCREMENTAL_ORDER_RETRIEVAL,
            UNKNOWN,
            "no updated-since filter or ordering parameter evidenced",
            _CHECKED,
        ),
        Capability(
            Feature.VARIANT_STOCK,
            DOC,
            f"{_REF}: choices[].stock_available (optional)",
            _CHECKED,
            notes="Read only; semantics (absolute vs. per-option limit) unverified.",
        ),
        Capability(
            Feature.REFUND_STATUS,
            DOC,
            f"{_REF}: order.status values payment_success, fulfilled, refunded",
            _CHECKED,
            notes="The full status enumeration is not known.",
        ),
        Capability(Feature.CANCELLATION_STATUS, UNKNOWN, "no evidence", _CHECKED),
        Capability(Feature.WEBHOOKS, UNKNOWN, "no evidence", _CHECKED),
        Capability(Feature.RATE_LIMIT_HEADERS, UNKNOWN, "no evidence", _CHECKED),
        Capability(Feature.SET_INVENTORY, UNKNOWN, "no evidence", _CHECKED),
        Capability(
            Feature.FULFILL_SHIPMENT,
            DOC,
            f"{_REF}: PATCH orders/{{id}} with status=fulfilled, tracking_code, tracking_url",
            _CHECKED,
            notes="Parameters are sent as a query string by the reference plugin. Not "
            "implemented in Phase 0.",
        ),
        Capability(Feature.PARTIAL_FULFILLMENT, UNKNOWN, "no evidence", _CHECKED),
        Capability(
            Feature.TRACKING,
            DOC,
            f"{_REF}: order.tracking_code, order.tracking_url",
            _CHECKED,
            notes="Whether tracking is mandatory for fulfillment is unknown.",
        ),
        Capability(Feature.PUBLISH_LISTING, UNKNOWN, "no evidence", _CHECKED),
        Capability(Feature.UPDATE_PRICE, UNKNOWN, "no evidence", _CHECKED),
    ),
)
