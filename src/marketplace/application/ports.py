"""Ports: what application services need from adapters, as typed internal models."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from marketplace.domain.capabilities import CapabilityMatrix
from marketplace.domain.listings import Listing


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
