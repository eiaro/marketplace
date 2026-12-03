from __future__ import annotations

from decimal import Decimal

import pytest

from marketplace.domain.listings import Money
from marketplace.domain.pricing import unit_price_from_pack


def eur(value: str) -> Money:
    return Money(Decimal(value), "EUR")


@pytest.mark.parametrize(
    ("pack", "units", "unit", "remainder"),
    [
        ("42.41", 5, "8.4820", "0.0000"),
        ("10.00", 3, "3.3333", "0.0001"),
        ("2.00", 3, "0.6667", "-0.0001"),
        ("0.0005", 2, "0.0003", "-0.0001"),  # HALF_UP, not banker's rounding (0.0002)
        ("7.50", 1, "7.5000", "0.0000"),
    ],
)
def test_unit_price_half_up_to_four_places(
    pack: str, units: int, unit: str, remainder: str
) -> None:
    result = unit_price_from_pack(eur(pack), units)
    assert result.unit_price == eur(unit)
    assert result.remainder == eur(remainder)
    # The original pack values are retained unchanged for reconciliation.
    assert result.pack_price == eur(pack)
    assert result.units_per_pack == units
    assert result.unit_price.amount * units + result.remainder.amount == Decimal(pack)


def test_agents_example_two_five_packs() -> None:
    # AT90S1200 sold as a 5-pack: an order of 2 packs needs 10 physical units; the unit price
    # is derived from the pack price and never multiplied by the physical quantity.
    result = unit_price_from_pack(eur("4.95"), 5)
    assert result.unit_price == eur("0.9900")
    assert result.unit_price.amount * 10 == Decimal("9.9000")


@pytest.mark.parametrize("units", [0, -5])
def test_rejects_non_positive_units(units: int) -> None:
    with pytest.raises(ValueError, match="positive"):
        unit_price_from_pack(eur("1"), units)


@pytest.mark.parametrize("units", [2.0, True, "5"])
def test_rejects_non_integer_units(units: object) -> None:
    with pytest.raises(TypeError):
        unit_price_from_pack(eur("1"), units)  # type: ignore[arg-type]
