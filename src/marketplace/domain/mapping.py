"""Explicit, versioned mapping between an InvenTree part and a provider listing (AGENTS.md 5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from marketplace.domain.exposure import validate_share_percent
from marketplace.domain.listings import ExternalRef

MAX_UNITS_PER_PACK = 1_000_000
MAPPABLE_RESOURCES = frozenset({"product", "product_option_choice"})


class MappingError(Exception):
    """A mapping request violates an invariant. Messages are actionable and secret-free."""


class DuplicateMappingError(MappingError):
    pass


class ExposureLimitError(MappingError):
    pass


@dataclass(frozen=True)
class NewMapping:
    listing: ExternalRef
    part_id: int
    units_per_pack: int
    share_percent: Decimal

    def __post_init__(self) -> None:
        if self.listing.resource not in MAPPABLE_RESOURCES:
            raise MappingError(f"cannot map resource type '{self.listing.resource}'")
        for name in ("part_id", "units_per_pack"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise MappingError(f"{name} must be a positive integer")
        if self.units_per_pack > MAX_UNITS_PER_PACK:
            raise MappingError(f"units_per_pack must be <= {MAX_UNITS_PER_PACK}")
        try:
            validate_share_percent(self.share_percent)
        except (TypeError, ValueError) as error:
            raise MappingError(str(error)) from None


@dataclass(frozen=True)
class ListingMapping:
    mapping_id: int
    listing: ExternalRef
    part_id: int
    units_per_pack: int
    share_percent: Decimal
    active: bool
    version: int
    created_at: datetime
    updated_at: datetime
