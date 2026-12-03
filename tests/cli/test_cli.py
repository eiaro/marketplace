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
    assert states["set_inventory"] == "documented_unverified"
    assert states["update_price"] == "unsupported"
    assert states["list_listings"] == "supported_verified"
    assert all(c["state"] != "supported_verified" for c in matrix["capabilities"] if c["write"])


def test_capabilities_unknown_provider() -> None:
    result = runner.invoke(cli.app, ["capabilities", "--provider", "shopify"])
    assert result.exit_code == cli.ExitCode.CONFIG


def test_listings_list_table_and_json(
    requests_seen: list[httpx.Request], env: dict[str, str]
) -> None:
    table = runner.invoke(cli.app, ["listings", "list"], env=env)
    assert table.exit_code == 0, table.output
    assert "placeholder-title" in table.stdout
    assert "12.5 EUR" in table.stdout
    assert "1 listing(s) from 1 store(s)" in table.stdout

    as_json = runner.invoke(cli.app, ["listings", "list", "--json"], env=env)
    (store,) = json.loads(as_json.stdout)["stores"]
    (listing,) = store["listings"]
    assert listing["ref"] == "lectronz:lectronz-main:product:1001"
    assert listing["price"] == {"amount": "12.5", "currency": "EUR"}
    # Listings need no InvenTree access, and nothing but GET is sent.
    assert {r.url.host for r in requests_seen} == {"lectronz.com"}
    assert {r.method for r in requests_seen} == {"GET"}
    assert LECTRONZ_TOKEN not in table.output + as_json.output


def test_listings_list_strips_terminal_control_characters(
    requests_seen: list[httpx.Request], env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    page = load_fixture("lectronz/products_page.json")
    page["products"][0]["title"] = "evil\x1b[2Jtitle\r\nnext"
    monkeypatch.setitem(ROUTES, ("lectronz.com", "/api/v1/products"), (200, page))
    result = runner.invoke(cli.app, ["listings", "list"], env=env)
    assert result.exit_code == 0
    assert "\x1b" not in result.stdout
    assert "evil [2Jtitle  next" in result.stdout


def test_listings_list_partial_failure_exit_codes(
    env: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] == "Bearer second-token":
            return httpx.Response(401, json=load_fixture("lectronz/error_401.json"))
        status, body = ROUTES[(request.url.host, request.url.path)]
        return httpx.Response(status, json=body)

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(cli, "LectronzReader", partial(LectronzReader, transport=transport))
    config = (REPO_ROOT / "config.example.toml").read_text(encoding="utf-8")
    config += '\n[[stores]]\nid = "second"\nprovider = "lectronz"\ntoken_env = "SECOND_TOKEN"\n'
    path = tmp_path / "two.toml"
    path.write_text(config, encoding="utf-8")
    env["MARKETPLACE_CONFIG"] = str(path)

    missing = runner.invoke(cli.app, ["listings", "list"], env=env)  # SECOND_TOKEN unset
    assert missing.exit_code == cli.ExitCode.CONFIG
    assert "store second" in missing.stderr

    env["SECOND_TOKEN"] = "second-token"
    partial_result = runner.invoke(cli.app, ["listings", "list"], env=env)
    assert partial_result.exit_code == cli.ExitCode.PARTIAL
    assert "placeholder-title" in partial_result.stdout
    assert "HTTP 401" in partial_result.stderr

    only_second = runner.invoke(cli.app, ["listings", "list", "--store", "second"], env=env)
    assert only_second.exit_code == cli.ExitCode.FAILURE

    only_first = runner.invoke(cli.app, ["listings", "list", "--store", "lectronz-main"], env=env)
    assert only_first.exit_code == cli.ExitCode.OK


def test_listings_list_unknown_store(env: dict[str, str]) -> None:
    result = runner.invoke(cli.app, ["listings", "list", "--store", "nope"], env=env)
    assert result.exit_code == cli.ExitCode.CONFIG


def test_piped_output_is_utf8_even_on_legacy_code_pages() -> None:
    import subprocess
    import sys

    script = (
        "from marketplace.cli.main import _ensure_utf8_output\n"
        "_ensure_utf8_output()\n"
        "print('10 k\u03a9 \u2013 \u00b5F')\n"
    )
    env = {k: v for k, v in __import__("os").environ.items() if k != "PYTHONIOENCODING"}
    env["PYTHONUTF8"] = "0"
    completed = subprocess.run(  # noqa: S603 - fixed interpreter and script
        [sys.executable, "-c", script], capture_output=True, check=True, env=env
    )
    assert completed.stdout.decode("utf-8").strip() == "10 k\u03a9 \u2013 \u00b5F"
