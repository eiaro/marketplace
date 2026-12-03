from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from marketplace.application.mappings import (
    AddMappingPlan,
    AddMappingRequest,
    apply_add_mapping,
    plan_add_mapping,
    unmapped,
)
from marketplace.application.ports import InvenTreePart
from marketplace.domain.exposure import exceeds_exposure_limit
from marketplace.domain.listings import ExternalRef, Listing, ListingVariant, Money
from marketplace.domain.mapping import ExposureLimitError, ListingMapping, MappingError, NewMapping

D = Decimal
NOW = datetime(2026, 12, 3, tzinfo=UTC)
HUNDRED = Decimal(100)
PART = InvenTreePart(123, "AT90S1200-4SI", "IC-1", True, True, False, None)


def ref(external_id: str, resource: str = "product") -> ExternalRef:
    return ExternalRef("lectronz", "main", resource, external_id)


def listing(pid: str = "1329", variants: tuple[ListingVariant, ...] = ()) -> Listing:
    return Listing(
        ref(pid), "TXE8116 (3-pack)", "draft", "SKU", Money(D("42.41"), "EUR"), 0, variants
    )


CHOICE = ListingVariant(ref("1329.12", "product_option_choice"), "Pack", "5 pcs", None, 4)


@dataclass
class FakeParts:
    part: InvenTreePart | None = PART

    def get_part(self, part_id: int) -> InvenTreePart | None:
        return self.part if self.part and self.part.pk == part_id else None


@dataclass
class FakeListings:
    item: Listing | None = field(default_factory=listing)
    provider: str = "lectronz"
    store_id: str = "main"

    def get_listing(self, listing_id: str) -> Listing | None:
        return self.item if self.item and self.item.ref.external_id == listing_id else None


@dataclass
class FakeRepo:
    rows: list[ListingMapping] = field(default_factory=list)

    def add(self, mapping: NewMapping, *, max_exposure_percent: Decimal) -> ListingMapping:
        shares = [m.share_percent for m in self.rows if m.part_id == mapping.part_id]
        if exceeds_exposure_limit([*shares, mapping.share_percent], max_exposure_percent):
            raise ExposureLimitError("limit")
        row = ListingMapping(
            len(self.rows) + 1,
            mapping.listing,
            mapping.part_id,
            mapping.units_per_pack,
            mapping.share_percent,
            True,
            1,
            NOW,
            NOW,
        )
        self.rows.append(row)
        return row

    def deactivate(self, mapping_id: int) -> ListingMapping:  # pragma: no cover - unused
        raise NotImplementedError

    def get(self, mapping_id: int) -> ListingMapping | None:  # pragma: no cover - unused
        return None

    def find_active(self, listing: ExternalRef) -> ListingMapping | None:
        return next((m for m in self.rows if m.listing == listing and m.active), None)

    def list_mappings(
        self, *, active_only: bool = True, part_id: int | None = None
    ) -> Sequence[ListingMapping]:
        return [m for m in self.rows if part_id in (None, m.part_id)]


def request(**changes: object) -> AddMappingRequest:
    values: dict[str, object] = {
        "store_id": "main",
        "provider": "lectronz",
        "listing_id": "1329",
        "choice_id": None,
        "part_id": 123,
        "units_per_pack": 3,
        "share_percent": D(100),
    }
    values.update(changes)
    return AddMappingRequest(**values)  # type: ignore[arg-type]


def plan(
    req: AddMappingRequest | None = None,
    *,
    parts: FakeParts | None = None,
    listings: FakeListings | None = None,
    repo: FakeRepo | None = None,
    limit: Decimal = HUNDRED,
) -> AddMappingPlan:
    return plan_add_mapping(
        req or request(),
        parts=parts or FakeParts(),
        listings=listings or FakeListings(),
        repo=repo or FakeRepo(),
        max_exposure_percent=limit,
    )


def test_valid_plan_previews_unit_price_and_exposure() -> None:
    result = plan()
    assert result.ok, result.problems
    assert result.target == ref("1329")
    assert result.unit_price is not None
    assert result.unit_price.unit_price == Money(D("14.1367"), "EUR")
    assert result.resulting_share_percent == D(100)
    assert any("draft" in w for w in result.warnings)


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        (FakeParts(None), "does not exist"),
        (FakeParts(InvenTreePart(123, "x", None, False, True, False, None)), "inactive"),
        (FakeParts(InvenTreePart(123, "x", None, True, False, False, None)), "not marked salable"),
        (FakeParts(InvenTreePart(123, "x", None, True, True, True, None)), "virtual"),
    ],
)
def test_part_problems_block(parts: FakeParts, expected: str) -> None:
    result = plan(parts=parts)
    assert not result.ok
    assert any(expected in p for p in result.problems)


def test_missing_listing_and_choice() -> None:
    assert any("does not exist" in p for p in plan(listings=FakeListings(None)).problems)
    no_choice = plan(request(choice_id="99"), listings=FakeListings(listing(variants=(CHOICE,))))
    assert any("no option choice 99" in p for p in no_choice.problems)


def test_choice_mapping_targets_scoped_choice() -> None:
    result = plan(request(choice_id="12"), listings=FakeListings(listing(variants=(CHOICE,))))
    assert result.ok, result.problems
    assert result.target == ref("1329.12", "product_option_choice")
    assert result.unit_price is None


def test_product_level_mapping_of_listing_with_options_warns() -> None:
    result = plan(listings=FakeListings(listing(variants=(CHOICE,))))
    assert any("--choice-id" in w for w in result.warnings)


def test_duplicate_and_exposure_problems() -> None:
    repo = FakeRepo()
    apply_add_mapping(plan(repo=repo), repo)
    again = plan(repo=repo)
    assert any("already mapped" in p for p in again.problems)
    second = plan(
        request(listing_id="1329", choice_id="12", share_percent=D(100)),
        repo=repo,
        listings=FakeListings(listing(variants=(CHOICE,))),
    )
    assert any("exposed at 200%" in p for p in second.problems)
    over = plan(
        request(choice_id="12"),
        repo=repo,
        limit=D(200),
        listings=FakeListings(listing(variants=(CHOICE,))),
    )
    assert over.ok
    assert any("over-committed at 200%" in w for w in over.warnings)


def test_invalid_request_values_are_problems() -> None:
    result = plan(request(units_per_pack=0))
    assert any("units_per_pack" in p for p in result.problems)


def test_apply_refuses_plans_with_problems() -> None:
    with pytest.raises(MappingError, match="refusing"):
        apply_add_mapping(plan(parts=FakeParts(None)), FakeRepo())


def test_unmapped_filter() -> None:
    plain = listing("1")
    with_choices = listing(
        "2",
        (
            ListingVariant(ref("2.1", "product_option_choice"), "o", "a", None, 1),
            ListingVariant(ref("2.2", "product_option_choice"), "o", "b", None, 1),
        ),
    )
    rows = [
        ListingMapping(1, ref("2.1", "product_option_choice"), 5, 1, D(50), True, 1, NOW, NOW),
    ]
    assert unmapped([plain, with_choices], rows) == [plain, with_choices]
    rows.append(
        ListingMapping(2, ref("2.2", "product_option_choice"), 5, 1, D(50), True, 1, NOW, NOW)
    )
    rows.append(ListingMapping(3, ref("1"), 6, 1, D(100), False, 2, NOW, NOW))  # inactive
    assert unmapped([plain, with_choices], rows) == [plain]
