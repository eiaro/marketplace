"""`doctor`: read-only diagnostics of configuration, credentials and API access.

Performs no writes, creates no test orders and changes no stock (AGENTS.md section 10).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from marketplace.application.compatibility import (
    MINIMUM_INVENTREE_API_VERSION,
    VERIFIED_INVENTREE_API_VERSIONS,
    Compatibility,
    assess_api_version,
)
from marketplace.application.ports import InvenTreeReader, ProviderReader, StorageStatus
from marketplace.config.settings import Config, ConfigError
from marketplace.domain.errors import ErrorClass, IntegrationError

# Read access needed by the planned order-import and stock workflows.
REQUIRED_VIEW_ROLES = ("part", "stock", "stock_location", "sales_order")


class CheckStatus(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: CheckStatus
    summary: str
    error_class: str | None = None
    hint: str | None = None


@dataclass
class DoctorReport:
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def status(self) -> CheckStatus:
        statuses = {check.status for check in self.checks}
        if CheckStatus.FAIL in statuses:
            return CheckStatus.FAIL
        if CheckStatus.WARN in statuses:
            return CheckStatus.WARN
        return CheckStatus.OK


def _failure(name: str, error: IntegrationError | ConfigError) -> CheckResult:
    if isinstance(error, ConfigError):
        return CheckResult(name, CheckStatus.FAIL, str(error), error_class="configuration")
    hint = None
    if error.is_authentication_failure:
        hint = "Verify the token is valid and belongs to the intended service account."
    elif error.error_class is ErrorClass.TRANSIENT:
        hint = "The service may be temporarily unreachable; check URL, network and TLS."
    return CheckResult(name, CheckStatus.FAIL, str(error), error_class=error.error_class, hint=hint)


def _check_policy(config: Config) -> CheckResult:
    return CheckResult(
        "config.policy",
        CheckStatus.OK,
        f"policy mode is '{config.policy.mode}': no external writes are possible",
    )


def _check_inventree(factory: Callable[[], InvenTreeReader]) -> list[CheckResult]:
    results: list[CheckResult] = []
    try:
        reader = factory()
    except ConfigError as error:
        return [_failure("inventree.credentials", error)]

    try:
        info = reader.get_server_info()
    except IntegrationError as error:
        return [_failure("inventree.server", error)]

    compatibility = assess_api_version(info.api_version)
    summary = f"InvenTree {info.version}, API version {info.api_version} ({compatibility})"
    if compatibility is Compatibility.VERIFIED:
        results.append(CheckResult("inventree.server", CheckStatus.OK, summary))
    elif compatibility is Compatibility.UNVERIFIED_NEWER:
        verified = ", ".join(str(v) for v in sorted(VERIFIED_INVENTREE_API_VERSIONS))
        results.append(
            CheckResult(
                "inventree.server",
                CheckStatus.WARN,
                summary,
                hint=f"Verified API versions: {verified}. "
                "Test this version before enabling writes.",
            )
        )
    else:
        results.append(
            CheckResult(
                "inventree.server",
                CheckStatus.FAIL,
                summary,
                hint=f"Minimum supported API version is {MINIMUM_INVENTREE_API_VERSION}.",
            )
        )

    try:
        user = reader.get_current_user()
    except IntegrationError as error:
        results.append(_failure("inventree.auth", error))
        return results
    if user.is_superuser or user.is_staff:
        results.append(
            CheckResult(
                "inventree.auth",
                CheckStatus.WARN,
                f"authenticated as '{user.username}' with staff/superuser rights",
                hint="Use a dedicated least-privilege service account for normal operation.",
            )
        )
    else:
        results.append(
            CheckResult("inventree.auth", CheckStatus.OK, f"authenticated as '{user.username}'")
        )

    try:
        roles = reader.get_roles()
    except IntegrationError as error:
        results.append(_failure("inventree.roles", error))
        return results
    missing = [role for role in REQUIRED_VIEW_ROLES if "view" not in roles.get(role, frozenset())]
    if missing:
        results.append(
            CheckResult(
                "inventree.roles",
                CheckStatus.WARN,
                f"missing 'view' permission for: {', '.join(missing)}",
                hint="Grant read access to these rule sets for the service account's group.",
            )
        )
    else:
        results.append(
            CheckResult(
                "inventree.roles",
                CheckStatus.OK,
                f"read access to {', '.join(REQUIRED_VIEW_ROLES)}",
            )
        )
    return results


def _check_provider(store_id: str, factory: Callable[[], ProviderReader]) -> CheckResult:
    name = f"store.{store_id}"
    try:
        reader = factory()
    except ConfigError as error:
        return _failure(name, error)
    try:
        result = reader.probe()
    except IntegrationError as error:
        return _failure(name, error)
    return CheckResult(
        name,
        CheckStatus.OK,
        f"{reader.provider}: listings and orders endpoints readable "
        f"({result.listings_on_first_page} listing(s), {result.orders_on_first_page} order(s) "
        "on first page; contents not retained)",
    )


@dataclass(frozen=True)
class StoreProbe:
    store_id: str
    enabled: bool
    factory: Callable[[], ProviderReader]


def _check_storage(storage: Callable[[], StorageStatus]) -> CheckResult:
    try:
        status = storage()
    except Exception as error:  # noqa: BLE001 - reported as a failed check, not swallowed
        return CheckResult("storage", CheckStatus.FAIL, f"state database unreadable: {error}")
    if not status.exists:
        return CheckResult(
            "storage",
            CheckStatus.WARN,
            "state database not initialised",
            hint="Run 'marketplace db upgrade --apply' to create it.",
        )
    if status.version > status.latest:
        return CheckResult(
            "storage",
            CheckStatus.FAIL,
            f"schema {status.version} is newer than supported ({status.latest})",
            hint="Upgrade the program or restore a backup matching this version.",
        )
    if status.version < status.latest:
        return CheckResult(
            "storage",
            CheckStatus.WARN,
            f"schema {status.version} is outdated (latest {status.latest})",
            hint="Back up with 'marketplace db backup', then 'marketplace db upgrade --apply'.",
        )
    return CheckResult("storage", CheckStatus.OK, f"schema version {status.version} (current)")


def run_doctor(
    config: Config,
    inventree_factory: Callable[[], InvenTreeReader],
    stores: Sequence[StoreProbe],
    storage: Callable[[], StorageStatus] | None = None,
) -> DoctorReport:
    report = DoctorReport()
    report.checks.append(_check_policy(config))
    if storage is not None:
        report.checks.append(_check_storage(storage))
    report.checks.extend(_check_inventree(inventree_factory))
    if not stores:
        report.checks.append(
            CheckResult("stores", CheckStatus.WARN, "no marketplace stores are configured")
        )
    for store in stores:
        if not store.enabled:
            report.checks.append(
                CheckResult(f"store.{store.store_id}", CheckStatus.SKIP, "store is disabled")
            )
            continue
        report.checks.append(_check_provider(store.store_id, store.factory))
    return report
