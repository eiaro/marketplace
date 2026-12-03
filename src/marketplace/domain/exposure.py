"""Share-based stock exposure quotas (ADR-0010, AGENTS.md section 7).

Pure arithmetic: no I/O. Inputs are integer physical units; all rounding is downward so that
exposed units never exceed the configured share of a pool.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

DEFAULT_MAX_EXPOSURE_PERCENT = Decimal(100)
ABSOLUTE_MAX_EXPOSURE_PERCENT = Decimal(1000)


@dataclass(frozen=True)
class ListingShare:
    key: Hashable
    units_per_pack: int
    share_percent: Decimal

    def __post_init__(self) -> None:
        if isinstance(self.units_per_pack, bool) or self.units_per_pack <= 0:
            raise ValueError("units_per_pack must be a positive integer")
        validate_share_percent(self.share_percent)


@dataclass(frozen=True)
class PoolQuotas:
    packs: dict[Hashable, int]
    exposed_units: int
    available_units: int
    total_share_percent: Decimal
    problems: tuple[str, ...] = ()


def validate_share_percent(value: Decimal) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise TypeError("share_percent must be a finite Decimal")
    if value <= 0 or value > ABSOLUTE_MAX_EXPOSURE_PERCENT:
        raise ValueError(f"share_percent must be > 0 and <= {ABSOLUTE_MAX_EXPOSURE_PERCENT}")


def validate_max_exposure_percent(value: Decimal) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise TypeError("max exposure percent must be a finite Decimal")
    if value <= 0 or value > ABSOLUTE_MAX_EXPOSURE_PERCENT:
        raise ValueError(f"max exposure percent must be > 0 and <= {ABSOLUTE_MAX_EXPOSURE_PERCENT}")


def exceeds_exposure_limit(shares: Sequence[Decimal], max_percent: Decimal) -> bool:
    validate_max_exposure_percent(max_percent)
    return sum(shares, Decimal(0)) > max_percent


def compute_quotas(
    available_units: int,
    shares: Sequence[ListingShare],
    max_percent: Decimal = DEFAULT_MAX_EXPOSURE_PERCENT,
) -> PoolQuotas:
    """Packs to expose per listing of one stock pool.

    packs = floor(floor(available * share / 100) / units_per_pack). A pool whose shares exceed
    the exposure limit gets zero quotas and a problem report instead of a partial guess.
    """
    if isinstance(available_units, bool) or not isinstance(available_units, int):
        raise TypeError("available_units must be an int (a failed read must not reach here)")
    keys = [s.key for s in shares]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate listing keys in one pool")
    problems: list[str] = []
    total = sum((s.share_percent for s in shares), Decimal(0))
    available = available_units
    if available < 0:
        problems.append(f"negative availability {available_units} clamped to 0")
        available = 0
    if exceeds_exposure_limit([s.share_percent for s in shares], max_percent):
        problems.append(
            f"shares total {total}% exceed the exposure limit of {max_percent}%; nothing exposed"
        )
        return PoolQuotas({s.key: 0 for s in shares}, 0, available, total, tuple(problems))

    packs: dict[Hashable, int] = {}
    exposed = 0
    for share in shares:
        units = int((Decimal(available) * share.share_percent / 100).to_integral_value(ROUND_FLOOR))
        packs[share.key] = units // share.units_per_pack
        exposed += packs[share.key] * share.units_per_pack
    return PoolQuotas(packs, exposed, available, total, tuple(problems))
