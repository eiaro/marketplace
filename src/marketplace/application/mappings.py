"""Mapping use cases: preview then apply (AGENTS.md sections 5 and 10).

Planning only reads (InvenTree part, provider listing, local mappings). Applying writes only
the local state database; it never writes to InvenTree or a marketplace.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from marketplace.application.ports import (
    InvenTreePart,
    ListingLookup,
    MappingRepository,
    PartReader,
)
from marketplace.domain.exposure import exceeds_exposure_limit
from marketplace.domain.listings import ExternalRef, Listing
from marketplace.domain.mapping import ListingMapping, MappingError, NewMapping
from marketplace.domain.pricing import UnitPrice, unit_price_from_pack


@dataclass(frozen=True)
class AddMappingRequest:
    store_id: str
    provider: str
    listing_id: str
    choice_id: str | None
    part_id: int
    units_per_pack: int
    share_percent: Decimal


@dataclass(frozen=True)
class AddMappingPlan:
    request: AddMappingRequest
    target: ExternalRef
    part: InvenTreePart | None
    listing: Listing | None
    existing_for_part: tuple[ListingMapping, ...]
    resulting_share_percent: Decimal
    max_exposure_percent: Decimal
    unit_price: UnitPrice | None
    problems: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.problems


def _target(request: AddMappingRequest) -> ExternalRef:
    if request.choice_id is None:
        return ExternalRef(request.provider, request.store_id, "product", request.listing_id)
    return ExternalRef(
        request.provider,
        request.store_id,
        "product_option_choice",
        f"{request.listing_id}.{request.choice_id}",
    )


def plan_add_mapping(
    request: AddMappingRequest,
    *,
    parts: PartReader,
    listings: ListingLookup,
    repo: MappingRepository,
    max_exposure_percent: Decimal,
) -> AddMappingPlan:
    problems: list[str] = []
    warnings: list[str] = []
    target = _target(request)
    try:
        NewMapping(target, request.part_id, request.units_per_pack, request.share_percent)
    except MappingError as error:
        problems.append(str(error))

    part = parts.get_part(request.part_id)
    if part is None:
        problems.append(f"InvenTree part {request.part_id} does not exist")
    else:
        if not part.active:
            problems.append(f"InvenTree part {part.pk} is inactive")
        if not part.salable:
            problems.append(f"InvenTree part {part.pk} is not marked salable")
        if part.virtual:
            problems.append(f"InvenTree part {part.pk} is virtual and holds no stock")
        if part.units:
            warnings.append(
                f"part quantities are in '{part.units}'; units-per-pack counts in that unit"
            )

    listing = listings.get_listing(request.listing_id)
    unit_price: UnitPrice | None = None
    if listing is None:
        problems.append(f"{request.provider} listing {request.listing_id} does not exist")
    else:
        if request.choice_id is None:
            if listing.variants:
                warnings.append(
                    f"listing has {len(listing.variants)} option choice(s); map each choice "
                    "with --choice-id if they differ in pack size"
                )
            unit_price = unit_price_from_pack(listing.price, max(request.units_per_pack, 1))
        else:
            if not any(v.ref == target for v in listing.variants):
                problems.append(
                    f"listing {request.listing_id} has no option choice {request.choice_id}"
                )
            warnings.append("unit price not shown: option price adjustments are unverified")
        if listing.status != "active":
            warnings.append(f"listing status is '{listing.status}' (not publicly listed)")

    if repo.find_active(target) is not None:
        problems.append(f"{target} is already mapped; deactivate the existing mapping first")
    existing = tuple(repo.list_mappings(part_id=request.part_id))
    shares = [m.share_percent for m in existing]
    total = sum(shares, Decimal(0)) + request.share_percent
    if exceeds_exposure_limit([*shares, request.share_percent], max_exposure_percent):
        problems.append(
            f"part {request.part_id} would be exposed at {total}% "
            f"(limit {max_exposure_percent}%); use --share to lower this mapping's share"
        )
    elif total > 100:
        warnings.append(f"part {request.part_id} is over-committed at {total}% of its stock")

    return AddMappingPlan(
        request=request,
        target=target,
        part=part,
        listing=listing,
        existing_for_part=existing,
        resulting_share_percent=total,
        max_exposure_percent=max_exposure_percent,
        unit_price=unit_price,
        problems=tuple(problems),
        warnings=tuple(warnings),
    )


def apply_add_mapping(plan: AddMappingPlan, repo: MappingRepository) -> ListingMapping:
    """Persist a previewed mapping. The repository re-checks invariants atomically."""
    if not plan.ok:
        raise MappingError("refusing to apply a plan with problems: " + "; ".join(plan.problems))
    request = plan.request
    return repo.add(
        NewMapping(plan.target, request.part_id, request.units_per_pack, request.share_percent),
        max_exposure_percent=plan.max_exposure_percent,
    )


def is_mapped(listing: Listing, active_refs: set[ExternalRef]) -> bool:
    """Mapped if the listing itself, or every one of its option choices, is mapped."""
    if listing.ref in active_refs:
        return True
    return bool(listing.variants) and all(v.ref in active_refs for v in listing.variants)


def unmapped(listings: Iterable[Listing], mappings: Sequence[ListingMapping]) -> list[Listing]:
    refs = {m.listing for m in mappings if m.active}
    return [listing for listing in listings if not is_mapped(listing, refs)]
