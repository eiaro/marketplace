from __future__ import annotations

from decimal import Decimal

import pytest

from marketplace.domain.listings import ExternalRef, Money


def test_external_ref_is_fully_scoped() -> None:
    ref = ExternalRef("lectronz", "store-a", "product", "42")
    assert str(ref) == "lectronz:store-a:product:42"
    # Same external id in another store is a different identity.
    assert ref != ExternalRef("lectronz", "store-b", "product", "42")


@pytest.mark.parametrize(
    "parts",
    [("", "s", "product", "1"), ("p", "s", "product", ""), ("p", "s:x", "product", "1")],
)
def test_external_ref_rejects_empty_or_ambiguous_parts(parts: tuple[str, str, str, str]) -> None:
    with pytest.raises(ValueError, match="ExternalRef"):
        ExternalRef(*parts)


def test_money_requires_decimal_and_iso_currency() -> None:
    assert Money(Decimal("0.10"), "EUR").amount == Decimal("0.10")
    with pytest.raises(TypeError, match="Decimal"):
        Money(0.1, "EUR")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="currency"):
        Money(Decimal(1), "eur")
    with pytest.raises(ValueError, match="finite"):
        Money(Decimal("NaN"), "EUR")
