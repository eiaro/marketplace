from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from marketplace.adapters.providers.lectronz.capabilities import LECTRONZ_V1
from marketplace.application.doctor import CheckStatus, DoctorReport, StoreProbe, run_doctor
from marketplace.application.ports import (
    InvenTreeServerInfo,
    InvenTreeUser,
    ProviderProbeResult,
    ProviderReader,
)
from marketplace.config.settings import Config, ConfigError, parse_config
from marketplace.domain.capabilities import CapabilityMatrix
from marketplace.domain.errors import ErrorClass, IntegrationError

CONFIG = parse_config({"schema_version": 1, "inventree": {"url": "https://i.example"}})
ALL_VIEW = {r: frozenset({"view"}) for r in ("part", "stock", "stock_location", "sales_order")}


@dataclass
class FakeInvenTree:
    api_version: int = 570
    staff: bool = False
    roles: Mapping[str, frozenset[str]] = field(default_factory=lambda: dict(ALL_VIEW))
    fail_with: IntegrationError | None = None

    def get_server_info(self) -> InvenTreeServerInfo:
        if self.fail_with:
            raise self.fail_with
        return InvenTreeServerInfo("InvenTree", "1.7.4", self.api_version, "test")

    def get_current_user(self) -> InvenTreeUser:
        return InvenTreeUser("svc", is_staff=self.staff, is_superuser=False)

    def get_roles(self) -> Mapping[str, frozenset[str]]:
        return self.roles


@dataclass
class FakeProvider:
    fail_with: IntegrationError | None = None
    provider: str = "lectronz"
    store_id: str = "s1"
    capabilities: CapabilityMatrix = LECTRONZ_V1

    def probe(self) -> ProviderProbeResult:
        if self.fail_with:
            raise self.fail_with
        return ProviderProbeResult(2, 1)


def run(
    inventree: FakeInvenTree, stores: list[StoreProbe] | None = None, config: Config = CONFIG
) -> DoctorReport:
    return run_doctor(config, lambda: inventree, stores or [])


def by_name(report: DoctorReport) -> dict[str, CheckStatus]:
    return {c.name: c.status for c in report.checks}


def store(provider: ProviderReader, enabled: bool = True) -> StoreProbe:
    return StoreProbe("s1", enabled, lambda: provider)


def test_healthy_setup() -> None:
    report = run(FakeInvenTree(), [store(FakeProvider())])
    assert report.status is CheckStatus.OK
    assert by_name(report) == {
        "config.policy": CheckStatus.OK,
        "inventree.server": CheckStatus.OK,
        "inventree.auth": CheckStatus.OK,
        "inventree.roles": CheckStatus.OK,
        "store.s1": CheckStatus.OK,
    }


@pytest.mark.parametrize(
    ("api_version", "expected"), [(590, CheckStatus.WARN), (500, CheckStatus.FAIL)]
)
def test_api_version_policy(api_version: int, expected: CheckStatus) -> None:
    report = run(FakeInvenTree(api_version=api_version), [store(FakeProvider())])
    assert by_name(report)["inventree.server"] is expected


def test_privileged_account_and_missing_roles_warn() -> None:
    report = run(FakeInvenTree(staff=True, roles={"part": frozenset({"view"})}))
    checks = by_name(report)
    assert checks["inventree.auth"] is CheckStatus.WARN
    assert checks["inventree.roles"] is CheckStatus.WARN
    roles_check = next(c for c in report.checks if c.name == "inventree.roles")
    assert "stock, stock_location, sales_order" in roles_check.summary


def test_no_stores_warns() -> None:
    assert by_name(run(FakeInvenTree()))["stores"] is CheckStatus.WARN


def test_unreachable_inventree_fails_and_stops_dependent_checks() -> None:
    error = IntegrationError("GET api/ timed out", error_class=ErrorClass.TRANSIENT, system="i")
    report = run(FakeInvenTree(fail_with=error))
    assert report.status is CheckStatus.FAIL
    assert "inventree.auth" not in by_name(report)
    failed = next(c for c in report.checks if c.name == "inventree.server")
    assert failed.error_class == "transient"
    assert failed.hint


def test_missing_credentials_are_configuration_failures() -> None:
    def no_token() -> FakeInvenTree:
        raise ConfigError("environment variable MARKETPLACE_INVENTREE_TOKEN is not set or empty")

    report = run_doctor(CONFIG, no_token, [])
    check = report.checks[1]
    assert (check.name, check.status, check.error_class) == (
        "inventree.credentials",
        CheckStatus.FAIL,
        "configuration",
    )


def test_store_failures_and_disabled_stores() -> None:
    auth = IntegrationError(
        "rejected",
        error_class=ErrorClass.PERMANENT,
        system="lectronz",
        is_authentication_failure=True,
    )
    report = run(
        FakeInvenTree(),
        [store(FakeProvider(fail_with=auth)), StoreProbe("s2", False, lambda: FakeProvider())],
    )
    checks = by_name(report)
    assert checks["store.s1"] is CheckStatus.FAIL
    assert checks["store.s2"] is CheckStatus.SKIP
