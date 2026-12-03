"""Provider-neutral listing values (AGENTS.md sections 4 and 5)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

_CURRENCY = re.compile(r"^[A-Z]{3}$")


@dataclass(frozen=True, order=True)
class ExternalRef:
    """Scoped external identity: provider + account/store + resource type + external id.

    Never identify external objects by display name or SKU alone.
    """

    provider: str
    account: str
    resource: str
    external_id: str

    def __post_init__(self) -> None:
        for name in ("provider", "account", "resource", "external_id"):
            value = getattr(self, name)
            if not value or ":" in value:
                raise ValueError(f"ExternalRef.{name} must be non-empty and contain no ':'")

    def __str__(self) -> str:
        return f"{self.provider}:{self.account}:{self.resource}:{self.external_id}"


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str  # ISO 4217 code

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("Money.amount must be a Decimal, never a binary float")
        if not self.amount.is_finite():
            raise ValueError("Money.amount must be finite")
        if not _CURRENCY.match(self.currency):
            raise ValueError(f"invalid ISO 4217 currency code: {self.currency!r}")


@dataclass(frozen=True)
class ListingVariant:
    """One selectable option choice of a listing (e.g. a pack size)."""

    ref: ExternalRef
    option_name: str
    choice_name: str
    sku: str | None
    stock_available: int | None


@dataclass(frozen=True)
class Listing:
    """A marketplace listing as read from a provider. `status` is the provider's raw value."""

    ref: ExternalRef
    title: str
    status: str
    sku: str | None
    price: Money
    stock_available: int
    variants: tuple[ListingVariant, ...] = ()
