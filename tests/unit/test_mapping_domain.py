from __future__ import annotations

from decimal import Decimal

import pytest

from marketplace.domain.listings import ExternalRef
from marketplace.domain.mapping import MappingError, NewMapping

PRODUCT = ExternalRef("lectronz", "main", "product", "1329")


def test_valid_mapping() -> None:
    mapping = NewMapping(PRODUCT, 123, 5, Decimal(100))
    assert mapping.units_per_pack == 5


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"part_id": 0}, "part_id"),
        ({"part_id": True}, "part_id"),
        ({"units_per_pack": 0}, "units_per_pack"),
        ({"units_per_pack": 2_000_000}, "units_per_pack"),
        ({"share_percent": Decimal(0)}, "share_percent"),
        ({"listing": ExternalRef("lectronz", "main", "order", "1")}, "resource type"),
    ],
)
def test_invalid_mappings(kwargs: dict[str, object], message: str) -> None:
    values: dict[str, object] = {
        "listing": PRODUCT,
        "part_id": 123,
        "units_per_pack": 5,
        "share_percent": Decimal(100),
        **kwargs,
    }
    with pytest.raises(MappingError, match=message):
        NewMapping(**values)  # type: ignore[arg-type]
