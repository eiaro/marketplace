"""Provider-neutral error classification (AGENTS.md section 6)."""

from __future__ import annotations

from enum import StrEnum


class ErrorClass(StrEnum):
    """How a failed integration call may be handled.

    TRANSIENT: may be retried with backoff (timeouts, 5xx, 429).
    PERMANENT: retrying the same request will not help (4xx, authentication, bad payload).
    CONFLICT: the remote state disagrees with the requested change (409, version mismatch).
    UNKNOWN_OUTCOME: a write may or may not have taken effect; reconcile before any retry.
    """

    TRANSIENT = "transient"
    PERMANENT = "permanent"
    CONFLICT = "conflict"
    UNKNOWN_OUTCOME = "unknown_outcome"


class IntegrationError(Exception):
    """An external call failed. The message must never contain secrets or personal data."""

    def __init__(
        self,
        message: str,
        *,
        error_class: ErrorClass,
        system: str,
        status_code: int | None = None,
        is_authentication_failure: bool = False,
    ) -> None:
        super().__init__(message)
        self.error_class = error_class
        self.system = system
        self.status_code = status_code
        self.is_authentication_failure = is_authentication_failure


class ContractError(IntegrationError):
    """A response was received but violates the expected contract (missing critical field)."""

    def __init__(self, message: str, *, system: str) -> None:
        super().__init__(message, error_class=ErrorClass.PERMANENT, system=system)


class CapabilityError(Exception):
    """An operation was requested that the provider capability matrix does not allow."""
