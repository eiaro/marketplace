"""Ports: what application services need from adapters, as typed internal models."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from marketplace.domain.capabilities import CapabilityMatrix
from marketplace.domain.listings import ExternalRef, Listing
from marketplace.domain.mapping import ListingMapping, NewMapping


@dataclass(frozen=True)
class InvenTreeServerInfo:
    server: str
    version: str
    api_version: int
    instance: str | None


@dataclass(frozen=True)
class InvenTreeUser:
    username: str
    is_staff: bool
    is_superuser: bool


class InvenTreeReader(Protocol):
    def get_server_info(self) -> InvenTreeServerInfo: ...

    def get_current_user(self) -> InvenTreeUser: ...

    def get_roles(self) -> Mapping[str, frozenset[str]]:
        """Role name -> granted permissions (view/add/change/delete)."""
        ...


@dataclass(frozen=True)
class ProviderProbeResult:
    """Outcome of a read-only connectivity probe. Contains counts only, never record data."""

    listings_on_first_page: int
    orders_on_first_page: int


class ProviderReader(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def store_id(self) -> str: ...

    @property
    def capabilities(self) -> CapabilityMatrix: ...

    def probe(self) -> ProviderProbeResult: ...


@dataclass(frozen=True)
class ListingReadResult:
    listings: tuple[Listing, ...]
    warnings: tuple[str, ...] = ()


class ListingReader(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def store_id(self) -> str: ...

    def list_listings(self) -> ListingReadResult:
        """Read all listings of the store (bounded pagination). Read-only."""
        ...


@dataclass(frozen=True)
class InvenTreePart:
    pk: int
    full_name: str
    ipn: str | None
    active: bool
    salable: bool
    virtual: bool
    units: str | None


class PartReader(Protocol):
    def get_part(self, part_id: int) -> InvenTreePart | None:
        """Return the part, or None if it does not exist."""
        ...


class ListingLookup(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def store_id(self) -> str: ...

    def get_listing(self, listing_id: str) -> Listing | None:
        """Return one listing by its provider id, or None if it does not exist."""
        ...


class MappingRepository(Protocol):
    def add(self, mapping: NewMapping, *, max_exposure_percent: Decimal) -> ListingMapping:
        """Atomically check uniqueness and the part's exposure limit, then insert.

        Raises DuplicateMappingError or ExposureLimitError.
        """
        ...

    def deactivate(self, mapping_id: int) -> ListingMapping:
        """Mark inactive (history is kept; mappings are never deleted)."""
        ...

    def get(self, mapping_id: int) -> ListingMapping | None: ...

    def find_active(self, listing: ExternalRef) -> ListingMapping | None: ...

    def list_mappings(
        self, *, active_only: bool = True, part_id: int | None = None
    ) -> Sequence[ListingMapping]: ...


class StorageStatus(Protocol):
    @property
    def exists(self) -> bool: ...

    @property
    def version(self) -> int: ...

    @property
    def latest(self) -> int: ...
