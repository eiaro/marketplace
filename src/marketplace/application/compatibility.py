"""InvenTree API compatibility policy (ADR-0006, docs/api/inventree.md).

The initial target is InvenTree 1.7.4, which reports API version 570 (verified against the
1.7.4 source tag, the published schema snapshot and a live 1.7.4 deployment on 2026-12-03).
Versions are added here only after verification; a newer server is reported as unverified,
not rejected, so read-only diagnostics keep working.
"""

from __future__ import annotations

from enum import StrEnum

MINIMUM_INVENTREE_API_VERSION = 570
VERIFIED_INVENTREE_API_VERSIONS: frozenset[int] = frozenset({570})


class Compatibility(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED_NEWER = "unverified_newer"
    UNSUPPORTED_OLDER = "unsupported_older"


def assess_api_version(api_version: int) -> Compatibility:
    if api_version in VERIFIED_INVENTREE_API_VERSIONS:
        return Compatibility.VERIFIED
    if api_version < MINIMUM_INVENTREE_API_VERSION:
        return Compatibility.UNSUPPORTED_OLDER
    return Compatibility.UNVERIFIED_NEWER
