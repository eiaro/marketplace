from __future__ import annotations

from decimal import Decimal

from marketplace.application.listings import StoreSource, collect_listings
from marketplace.application.ports import ListingReader, ListingReadResult
from marketplace.config.settings import ConfigError
from marketplace.domain.errors import ErrorClass, IntegrationError
from marketplace.domain.listings import ExternalRef, Listing, Money

LISTING = Listing(
    ref=ExternalRef("lectronz", "a", "product", "1"),
    title="t",
    status="active",
    sku=None,
    price=Money(Decimal("1.00"), "EUR"),
    stock_available=1,
)


class Ok:
    provider = "lectronz"
    store_id = "a"

    def list_listings(self) -> ListingReadResult:
        return ListingReadResult((LISTING,), ("w",))


class Broken:
    provider = "lectronz"
    store_id = "b"

    def list_listings(self) -> ListingReadResult:
        raise IntegrationError("down", error_class=ErrorClass.TRANSIENT, system="lectronz")


def no_credentials() -> ListingReader:
    raise ConfigError("environment variable X is not set or empty")


def test_one_failing_store_does_not_hide_others() -> None:
    report = collect_listings(
        [
            StoreSource("a", "lectronz", Ok),
            StoreSource("b", "lectronz", Broken),
            StoreSource("c", "lectronz", no_credentials),
        ]
    )
    a, b, c = report.stores
    assert a.ok
    assert a.listings == (LISTING,)
    assert a.warnings == ("w",)
    assert (b.ok, b.error_class) == (False, "transient")
    assert (c.ok, c.error_class) == (False, "configuration")
    assert [s.store_id for s in report.failed] == ["b", "c"]
