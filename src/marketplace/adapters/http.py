"""Shared read-only HTTP client (AGENTS.md section 6).

Phase 0 deliberately exposes only GET. TLS verification is always on, redirects are not
followed (so credentials cannot be forwarded to another host), timeouts are explicit,
idempotent reads are retried with bounded exponential backoff and jitter, Retry-After is
respected, and authentication failures are never retried.
"""

from __future__ import annotations

import json
import random
import ssl
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx

from marketplace import __version__
from marketplace.config.settings import RetrySettings, TimeoutSettings
from marketplace.domain.errors import ContractError, ErrorClass, IntegrationError

USER_AGENT = f"inventree-marketplace-integration/{__version__}"


@dataclass(frozen=True)
class HttpOptions:
    timeouts: TimeoutSettings
    retry: RetrySettings
    ca_bundle: Path | None = None


def classify_status(status_code: int) -> ErrorClass:
    if status_code == 429 or status_code >= 500:
        return ErrorClass.TRANSIENT
    if status_code == 409:
        return ErrorClass.CONFLICT
    return ErrorClass.PERMANENT


def parse_retry_after(value: str | None, *, now: float | None = None) -> float | None:
    """Return the delay in seconds requested by a Retry-After header, if parseable."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    current = time.time() if now is None else now
    return max(0.0, when.timestamp() - current)


class ReadOnlyHttpClient:
    def __init__(
        self,
        *,
        system: str,
        base_url: str,
        headers: Mapping[str, str],
        options: HttpOptions,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._system = system
        self._retry = options.retry
        self._sleep = sleep
        self._jitter = jitter
        verify: ssl.SSLContext | bool = True
        if options.ca_bundle is not None:
            verify = ssl.create_default_context(cafile=str(options.ca_bundle))
        self._client = httpx.Client(
            base_url=base_url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json", **headers},
            timeout=httpx.Timeout(
                connect=options.timeouts.connect,
                read=options.timeouts.read,
                write=options.timeouts.read,
                pool=options.timeouts.connect,
            ),
            verify=verify,
            follow_redirects=False,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ReadOnlyHttpClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _backoff(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self._retry.max_retry_after_seconds)
        ceiling = min(
            self._retry.backoff_max_seconds, self._retry.backoff_base_seconds * 2.0**attempt
        )
        return ceiling * self._jitter()  # "full jitter"

    def get_json(self, path: str, params: Mapping[str, str | int] | None = None) -> Any:
        """GET a JSON document. Raises IntegrationError with a classified error.

        JSON numbers with a fraction or exponent are parsed as Decimal, never as binary float,
        so monetary values keep their exact representation.
        """
        label = f"GET {path}"
        attempt = 0
        while True:
            attempt += 1
            retry_after: float | None = None
            try:
                response = self._client.get(path, params=params)
            except httpx.TimeoutException:
                error = IntegrationError(
                    f"{label} timed out", error_class=ErrorClass.TRANSIENT, system=self._system
                )
            except httpx.TransportError as exc:
                error = IntegrationError(
                    f"{label} failed: {type(exc).__name__}",
                    error_class=ErrorClass.TRANSIENT,
                    system=self._system,
                )
            else:
                if response.is_success:
                    try:
                        return json.loads(response.content, parse_float=Decimal)
                    except ValueError:
                        raise ContractError(
                            f"{label} returned a non-JSON body", system=self._system
                        ) from None
                error = self._status_error(label, response)
                retry_after = parse_retry_after(response.headers.get("Retry-After"))

            if error.error_class is not ErrorClass.TRANSIENT or attempt >= self._retry.max_attempts:
                raise error
            self._sleep(self._backoff(attempt - 1, retry_after))

    def _status_error(self, label: str, response: httpx.Response) -> IntegrationError:
        status = response.status_code
        if response.is_redirect:
            return IntegrationError(
                f"{label} was redirected (HTTP {status}); redirects are not followed. "
                "Check the configured base URL (scheme, host, path).",
                error_class=ErrorClass.PERMANENT,
                system=self._system,
                status_code=status,
            )
        if status in (401, 403):
            return IntegrationError(
                f"{label} was rejected (HTTP {status}): check the API token and its permissions",
                error_class=ErrorClass.PERMANENT,
                system=self._system,
                status_code=status,
                is_authentication_failure=True,
            )
        return IntegrationError(
            f"{label} returned HTTP {status}",
            error_class=classify_status(status),
            system=self._system,
            status_code=status,
        )
