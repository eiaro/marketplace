"""Share-based quotas (ADR-0010). Shared inventory is not independent inventory."""

from __future__ import annotations

from decimal import Decimal

import pytest

from marketplace.domain.exposure import (
    ListingShare,
    compute_quotas,
    exceeds_exposure_limit,
)

D = Decimal


def test_single_listing_gets_whole_pool_in_packs() -> None:
    quotas = compute_quotas(50, [ListingShare("five", 5, D(100))])
    assert quotas.packs == {"five": 10}
    assert quotas.exposed_units == 50
    assert not quotas.problems


def test_agents_example_split_between_singles_and_five_packs() -> None:
    shares = [ListingShare("single", 1, D(50)), ListingShare("five", 5, D(50))]
    quotas = compute_quotas(50, shares)
    assert quotas.packs == {"single": 25, "five": 5}
    assert quotas.exposed_units == 50  # never more than the 50 physical units


def test_default_shares_on_two_listings_exceed_limit_and_expose_nothing() -> None:
    shares = [ListingShare("single", 1, D(100)), ListingShare("five", 5, D(100))]
    quotas = compute_quotas(50, shares)
    assert quotas.packs == {"single": 0, "five": 0}
    assert quotas.exposed_units == 0
    assert "exceed the exposure limit" in quotas.problems[0]


def test_deliberate_over_commit_exposes_more_than_stock() -> None:
    # AGENTS.md: 50 singles + 10 five-packs = 100 units of potential demand on 50 units.
    shares = [ListingShare("single", 1, D(100)), ListingShare("five", 5, D(100))]
    quotas = compute_quotas(50, shares, max_percent=D(200))
    assert quotas.packs == {"single": 50, "five": 10}
    assert quotas.exposed_units == 100
    assert quotas.total_share_percent == D(200)


def test_rounding_is_always_down() -> None:
    shares = [ListingShare("a", 3, D(50)), ListingShare("b", 1, D("33.3"))]
    quotas = compute_quotas(7, shares)
    # a: floor(3.5)=3 units -> 1 pack of 3; b: floor(2.331)=2 units -> 2 packs
    assert quotas.packs == {"a": 1, "b": 2}
    assert quotas.exposed_units == 5 <= 7


@pytest.mark.parametrize("available", [0, -4])
def test_zero_and_negative_availability(available: int) -> None:
    quotas = compute_quotas(available, [ListingShare("a", 1, D(100))])
    assert quotas.packs == {"a": 0}
    assert quotas.available_units == 0
    assert bool(quotas.problems) == (available < 0)


def test_pack_larger_than_share_exposes_nothing() -> None:
    assert compute_quotas(9, [ListingShare("ten", 10, D(100))]).packs == {"ten": 0}


def test_failed_reads_must_not_be_passed_as_numbers() -> None:
    with pytest.raises(TypeError, match="failed read"):
        compute_quotas(None, [ListingShare("a", 1, D(100))])  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        compute_quotas(5.0, [ListingShare("a", 1, D(100))])  # type: ignore[arg-type]


def test_invalid_shares_and_keys() -> None:
    with pytest.raises(ValueError, match="share_percent"):
        ListingShare("a", 1, D(0))
    with pytest.raises(ValueError, match="share_percent"):
        ListingShare("a", 1, D(1001))
    with pytest.raises(TypeError):
        ListingShare("a", 1, 50.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="units_per_pack"):
        ListingShare("a", 0, D(10))
    with pytest.raises(ValueError, match="duplicate"):
        compute_quotas(5, [ListingShare("a", 1, D(10)), ListingShare("a", 1, D(10))])


def test_exposure_limit_check() -> None:
    assert not exceeds_exposure_limit([D(60), D(40)], D(100))
    assert exceeds_exposure_limit([D(60), D("40.01")], D(100))
    with pytest.raises(ValueError, match="max exposure"):
        exceeds_exposure_limit([D(1)], D(1001))
