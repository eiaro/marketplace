"""Lectronz API v1 capability matrix. Keep in sync with docs/api/lectronz.md.

Official Lectronz API documentation could not be read on 2026-12-03 (all candidate
documentation URLs answered HTTP 401/404 without credentials). Evidence therefore comes from
(a) read-only runtime probes, unauthenticated and with the owner's store token (2026-12-03;
the store had one draft product and no orders), and (b) the MIT-licensed reference plugin
30350n/inventree_lectronz at commit d127b7c43f2ee053bc0a81200116fd992a087ba0.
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
            f"{_RUN}: GET orders -> {{limit, offset, total_count, orders[]}}; {_REF}: order fields",
            _CHECKED,
            notes="Envelope verified, but the store has no orders, so the order and line "
            "schema is not yet observed.",
        ),
        Capability(Feature.GET_ORDER, DOC, f"{_REF}: GET orders/{{id}}", _CHECKED),
        Capability(
            Feature.GET_INVENTORY,
            VERIFIED,
            f"{_RUN}: product.stock_available (integer)",
            _CHECKED,
        ),
        Capability(
            Feature.PAGINATION,
            VERIFIED,
            f"{_RUN}: offset/limit with total_count; default limit 20, maximum 150 "
            "(HTTP 400 above), negative offset is HTTP 400",
            _CHECKED,
            notes="Sort order and stability under concurrent inserts unknown.",
        ),
        Capability(
            Feature.STABLE_LISTING_IDS,
            DOC,
            f"{_RUN}: product.id is an integer",
            _CHECKED,
            notes="Stability across edits/status changes not yet observed.",
        ),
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
        Capability(
            Feature.RATE_LIMIT_HEADERS,
            UNKNOWN,
            f"{_RUN}: no rate-limit or Retry-After headers on 200/400 responses",
            _CHECKED,
            notes="Limits may still exist; behaviour under throttling not observed.",
        ),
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
