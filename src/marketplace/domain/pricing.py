"""Unit price derived from a pack price (ADR-0011)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from marketplace.domain.listings import Money

UNIT_PRICE_QUANTUM = Decimal("0.0001")  # 4 decimal places


@dataclass(frozen=True)
class UnitPrice:
    pack_price: Money
    units_per_pack: int
    unit_price: Money
    remainder: Money  # pack_price - unit_price * units_per_pack (per pack)


def unit_price_from_pack(pack_price: Money, units_per_pack: int) -> UnitPrice:
    """Divide a pack price by its units with ROUND_HALF_UP to 4 dp; keep the remainder.

    Never multiply a pack price by a physical quantity: derive the unit price instead.
    """
    if isinstance(units_per_pack, bool) or not isinstance(units_per_pack, int):
        raise TypeError("units_per_pack must be an int")
    if units_per_pack <= 0:
        raise ValueError("units_per_pack must be a positive integer")
    unit = (pack_price.amount / units_per_pack).quantize(UNIT_PRICE_QUANTUM, ROUND_HALF_UP)
    remainder = pack_price.amount - unit * units_per_pack
    return UnitPrice(
        pack_price=pack_price,
        units_per_pack=units_per_pack,
        unit_price=Money(unit, pack_price.currency),
        remainder=Money(remainder, pack_price.currency),
    )
