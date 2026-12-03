from __future__ import annotations

import pytest

from marketplace.adapters.providers.lectronz.capabilities import LECTRONZ_V1
from marketplace.domain.capabilities import (
    WRITE_FEATURES,
    Capability,
    CapabilityMatrix,
    CapabilityState,
    Feature,
)
from marketplace.domain.errors import CapabilityError


def matrix(state: CapabilityState) -> CapabilityMatrix:
    return CapabilityMatrix("p", "v1", (Capability(Feature.SET_INVENTORY, state, "test"),))


@pytest.mark.parametrize(
    "state",
    [CapabilityState.UNKNOWN, CapabilityState.UNSUPPORTED, CapabilityState.DOCUMENTED_UNVERIFIED],
)
def test_writes_fail_closed_unless_verified(state: CapabilityState) -> None:
    with pytest.raises(CapabilityError, match="set_inventory"):
        matrix(state).require_write(Feature.SET_INVENTORY)


def test_verified_write_is_permitted() -> None:
    capability = matrix(CapabilityState.SUPPORTED_VERIFIED).require_write(Feature.SET_INVENTORY)
    assert capability.is_write


def test_unrecorded_feature_is_unknown() -> None:
    empty = CapabilityMatrix("p", "v1")
    assert empty.get(Feature.WEBHOOKS).state is CapabilityState.UNKNOWN
    with pytest.raises(CapabilityError):
        empty.require_write(Feature.FULFILL_SHIPMENT)


def test_require_write_rejects_read_features() -> None:
    with pytest.raises(ValueError, match="not a write feature"):
        matrix(CapabilityState.SUPPORTED_VERIFIED).require_write(Feature.LIST_ORDERS)


def test_duplicate_entries_rejected() -> None:
    entry = Capability(Feature.WEBHOOKS, CapabilityState.UNKNOWN, "x")
    with pytest.raises(ValueError, match="duplicate"):
        CapabilityMatrix("p", "v1", (entry, entry))


def test_lectronz_has_no_verified_writes() -> None:
    # Only reads observed with an authenticated account are verified (docs/api/lectronz.md).
    verified = {
        c.feature for c in LECTRONZ_V1.capabilities if c.state is CapabilityState.SUPPORTED_VERIFIED
    }
    assert verified == {Feature.LIST_LISTINGS, Feature.GET_INVENTORY, Feature.PAGINATION}
    for feature in WRITE_FEATURES:
        with pytest.raises(CapabilityError):
            LECTRONZ_V1.require_write(feature)


def test_lectronz_matrix_records_every_feature_with_evidence() -> None:
    recorded = {c.feature for c in LECTRONZ_V1.capabilities}
    assert recorded == set(Feature)
    assert all(c.evidence and c.checked_on for c in LECTRONZ_V1.capabilities)
