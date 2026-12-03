"""CLI tests. HTTP is served by httpx.MockTransport; no network access."""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from marketplace.adapters.inventree.client import InvenTreeClient
from marketplace.adapters.providers.lectronz.client import LectronzReader
from marketplace.cli import main as cli
from tests.conftest import REPO_ROOT, load_fixture

INVENTREE_TOKEN = "inventree-secret-token-value"
LECTRONZ_TOKEN = "lectronz-secret-token-value"

ROUTES: dict[tuple[str, str], tuple[int, Any]] = {
    ("inventree.example.com", "/api/"): (200, load_fixture("inventree/api_root_570.json")),
    ("inventree.example.com", "/api/user/me/"): (200, load_fixture("inventree/user_me_570.json")),
    ("inventree.example.com", "/api/user/me/roles/"): (
        200,
        load_fixture("inventree/user_roles_570.json"),
    ),
    ("lectronz.com", "/api/v1/products"): (200, load_fixture("lectronz/products_page.json")),
    ("lectronz.com", "/api/v1/orders"): (200, load_fixture("lectronz/orders_page.json")),
}


@pytest.fixture
def requests_seen(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = ROUTES.get((request.url.host, request.url.path), (404, {}))
        return httpx.Response(status, json=body)

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(cli, "InvenTreeClient", partial(InvenTreeClient, transport=transport))
    monkeypatch.setattr(cli, "LectronzReader", partial(LectronzReader, transport=transport))
    return seen


@pytest.fixture
def env() -> dict[str, str]:
    return {
        "MARKETPLACE_CONFIG": str(REPO_ROOT / "config.example.toml"),
        "MARKETPLACE_INVENTREE_TOKEN": INVENTREE_TOKEN,
        "MARKETPLACE_LECTRONZ_MAIN_TOKEN": LECTRONZ_TOKEN,
    }


runner = CliRunner()


def test_doctor_json_is_read_only_and_secret_free(
    requests_seen: list[httpx.Request], env: dict[str, str]
) -> None:
    result = runner.invoke(cli.app, ["doctor", "--json"], env=env)
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert {c["name"] for c in payload["checks"]} >= {"inventree.server", "store.lectronz-main"}
    assert {r.method for r in requests_seen} == {"GET"}
    assert INVENTREE_TOKEN not in result.output
    assert LECTRONZ_TOKEN not in result.output


def test_doctor_reports_failure_exit_code(
    requests_seen: list[httpx.Request], env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(ROUTES, ("lectronz.com", "/api/v1/products"), (401, {}))
    result = runner.invoke(cli.app, ["doctor"], env=env)
    assert result.exit_code == cli.ExitCode.FAILURE
    assert "[FAIL] store.lectronz-main" in result.stdout


def test_doctor_missing_credentials_is_configuration_error(
    requests_seen: list[httpx.Request], env: dict[str, str]
) -> None:
    env["MARKETPLACE_LECTRONZ_MAIN_TOKEN"] = ""
    result = runner.invoke(cli.app, ["doctor"], env=env)
    assert result.exit_code == cli.ExitCode.CONFIG


def test_invalid_config_exit_code(tmp_path: Path) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_text('schema_version = 1\n[inventree]\nurl = "https://x.example"\nwrites = true\n')
    result = runner.invoke(cli.app, ["config", "validate", "--config", str(bad)])
    assert result.exit_code == cli.ExitCode.CONFIG
    assert "inventree.writes" in result.stderr


def test_config_validate_and_show_never_print_secrets(env: dict[str, str]) -> None:
    result = runner.invoke(cli.app, ["config", "validate"], env=env)
    assert result.exit_code == 0, result.output
    shown = runner.invoke(cli.app, ["config", "show"], env=env)
    assert shown.exit_code == 0
    assert json.loads(shown.stdout)["policy"]["mode"] == "read-only"
    for output in (result.output, shown.output):
        assert INVENTREE_TOKEN not in output
        assert LECTRONZ_TOKEN not in output


def test_config_validate_reports_missing_credentials(env: dict[str, str]) -> None:
    del env["MARKETPLACE_INVENTREE_TOKEN"]
    result = runner.invoke(cli.app, ["config", "validate"], env=env)
    assert result.exit_code == cli.ExitCode.CONFIG
    assert "MARKETPLACE_INVENTREE_TOKEN" in result.stderr


def test_capabilities_json() -> None:
    result = runner.invoke(cli.app, ["capabilities", "--provider", "lectronz", "--json"])
    assert result.exit_code == 0
    (matrix,) = json.loads(result.stdout)
    states = {c["feature"]: c["state"] for c in matrix["capabilities"]}
    assert states["set_inventory"] == "unknown"
    assert states["list_listings"] == "supported_verified"
    assert all(c["state"] != "supported_verified" for c in matrix["capabilities"] if c["write"])


def test_capabilities_unknown_provider() -> None:
    result = runner.invoke(cli.app, ["capabilities", "--provider", "shopify"])
    assert result.exit_code == cli.ExitCode.CONFIG
