"""Provider capability model (AGENTS.md section 6).

Capabilities are recorded per provider and API version together with their evidence.
Writes fail closed unless a capability is supported *and* runtime-verified.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from marketplace.domain.errors import CapabilityError


class CapabilityState(StrEnum):
    SUPPORTED_VERIFIED = "supported_verified"
    DOCUMENTED_UNVERIFIED = "documented_unverified"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class Feature(StrEnum):
    """Operations and contract properties tracked independently per provider."""

    # Reads
    LIST_LISTINGS = "list_listings"
    LIST_ORDERS = "list_orders"
    GET_ORDER = "get_order"
    GET_INVENTORY = "get_inventory"
    # Contract properties
    PAGINATION = "pagination"
    STABLE_LISTING_IDS = "stable_listing_ids"
    STABLE_VARIANT_IDS = "stable_variant_ids"
    STABLE_ORDER_LINE_IDS = "stable_order_line_ids"
    INCREMENTAL_ORDER_RETRIEVAL = "incremental_order_retrieval"
    VARIANT_STOCK = "variant_stock"
    REFUND_STATUS = "refund_status"
    CANCELLATION_STATUS = "cancellation_status"
    WEBHOOKS = "webhooks"
    RATE_LIMIT_HEADERS = "rate_limit_headers"
    # Writes
    SET_INVENTORY = "set_inventory"
    FULFILL_SHIPMENT = "fulfill_shipment"
    PARTIAL_FULFILLMENT = "partial_fulfillment"
    TRACKING = "tracking"
    PUBLISH_LISTING = "publish_listing"
    UPDATE_PRICE = "update_price"


WRITE_FEATURES = frozenset(
    {
        Feature.SET_INVENTORY,
        Feature.FULFILL_SHIPMENT,
        Feature.PARTIAL_FULFILLMENT,
        Feature.TRACKING,
        Feature.PUBLISH_LISTING,
        Feature.UPDATE_PRICE,
    }
)


@dataclass(frozen=True)
class Capability:
    feature: Feature
    state: CapabilityState
    evidence: str
    checked_on: date | None = None
    notes: str = ""

    @property
    def is_write(self) -> bool:
        return self.feature in WRITE_FEATURES


@dataclass(frozen=True)
class CapabilityMatrix:
    provider: str
    api_version: str
    capabilities: tuple[Capability, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        seen = [c.feature for c in self.capabilities]
        if len(seen) != len(set(seen)):
            raise ValueError(f"duplicate capability entries for provider {self.provider!r}")

    def get(self, feature: Feature) -> Capability:
        for capability in self.capabilities:
            if capability.feature is feature:
                return capability
        return Capability(feature, CapabilityState.UNKNOWN, evidence="not recorded")

    def require_write(self, feature: Feature) -> Capability:
        """Return the capability if a write may be attempted; otherwise raise.

        Only SUPPORTED_VERIFIED permits a write. Unknown, unsupported and merely documented
        capabilities fail closed with an actionable message.
        """
        if feature not in WRITE_FEATURES:
            raise ValueError(f"{feature} is not a write feature")
        capability = self.get(feature)
        if capability.state is not CapabilityState.SUPPORTED_VERIFIED:
            raise CapabilityError(
                f"{self.provider} {self.api_version}: '{feature}' is {capability.state}; "
                f"writes require a runtime-verified capability. Evidence: {capability.evidence}"
            )
        return capability
