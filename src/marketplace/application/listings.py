"""`listings list`: read listings from configured stores. Read-only."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from marketplace.application.ports import ListingReader
from marketplace.config.settings import ConfigError
from marketplace.domain.errors import IntegrationError
from marketplace.domain.listings import Listing


@dataclass(frozen=True)
class StoreSource:
    store_id: str
    provider: str
    factory: Callable[[], ListingReader]


@dataclass(frozen=True)
class StoreListings:
    store_id: str
    provider: str
    listings: tuple[Listing, ...] = ()
    warnings: tuple[str, ...] = ()
    error: str | None = None
    error_class: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class ListingsReport:
    stores: list[StoreListings] = field(default_factory=list)

    @property
    def failed(self) -> list[StoreListings]:
        return [s for s in self.stores if not s.ok]


def collect_listings(sources: Sequence[StoreSource]) -> ListingsReport:
    """Read each store independently; one store's failure does not hide the others."""
    report = ListingsReport()
    for source in sources:
        try:
            result = source.factory().list_listings()
        except ConfigError as error:
            report.stores.append(
                StoreListings(
                    source.store_id, source.provider, error=str(error), error_class="configuration"
                )
            )
            continue
        except IntegrationError as error:
            report.stores.append(
                StoreListings(
                    source.store_id,
                    source.provider,
                    error=str(error),
                    error_class=error.error_class,
                )
            )
            continue
        report.stores.append(
            StoreListings(source.store_id, source.provider, result.listings, result.warnings)
        )
    return report
