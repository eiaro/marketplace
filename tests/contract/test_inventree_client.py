"""Contract tests for the InvenTree adapter against API 570 schema-derived fixtures."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from marketplace.adapters.http import HttpOptions
from marketplace.adapters.inventree.client import InvenTreeClient
from marketplace.domain.errors import ContractError
from tests.conftest import load_fixture

ROUTES = {
    "/sub/api/": "inventree/api_root_570.json",
    "/sub/api/user/me/": "inventree/user_me_570.json",
    "/sub/api/user/me/roles/": "inventree/user_roles_570.json",
}


def client_for(
    http_options: HttpOptions, overrides: dict[str, Any] | None = None
) -> tuple[InvenTreeClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.path
        if overrides and path in overrides:
            return httpx.Response(200, json=overrides[path])
        if path in ROUTES:
            return httpx.Response(200, json=load_fixture(ROUTES[path]))
        return httpx.Response(404)

    client = InvenTreeClient(
        base_url="https://inventree.example.test/sub",
        token="tok-123",
        options=http_options,
        transport=httpx.MockTransport(handler),
    )
    return client, seen


def test_server_info_and_auth_header(http_options: HttpOptions) -> None:
    client, seen = client_for(http_options)
    info = client.get_server_info()
    assert (info.server, info.version, info.api_version) == ("InvenTree", "1.7.4", 570)
    assert seen[0].headers["Authorization"] == "Token tok-123"
    assert seen[0].method == "GET"


def test_current_user_and_roles(http_options: HttpOptions) -> None:
    client, _ = client_for(http_options)
    user = client.get_current_user()
    assert user.username == "marketplace-service"
    assert not user.is_staff
    assert not user.is_superuser
    roles = client.get_roles()
    assert roles["part"] == frozenset({"view"})
    assert roles["admin"] == frozenset()
    assert roles["sales_order"] == frozenset({"view", "add", "change"})


def test_unknown_fields_are_ignored(http_options: HttpOptions) -> None:
    root = {**load_fixture("inventree/api_root_570.json"), "brand_new_field": {"x": 1}}
    client, _ = client_for(http_options, {"/sub/api/": root})
    assert client.get_server_info().api_version == 570


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("apiVersion"),
        lambda d: d.update(apiVersion="570"),
        lambda d: d.pop("server"),
    ],
    ids=["missing-apiVersion", "string-apiVersion", "missing-server"],
)
def test_missing_or_mistyped_critical_fields_are_rejected(
    http_options: HttpOptions, mutate: Any
) -> None:
    root = load_fixture("inventree/api_root_570.json")
    mutate(root)
    client, _ = client_for(http_options, {"/sub/api/": root})
    with pytest.raises(ContractError):
        client.get_server_info()


def test_non_inventree_server_is_rejected(http_options: HttpOptions) -> None:
    root = {**load_fixture("inventree/api_root_570.json"), "server": "SomethingElse"}
    client, _ = client_for(http_options, {"/sub/api/": root})
    with pytest.raises(ContractError, match="does not identify an InvenTree server"):
        client.get_server_info()
