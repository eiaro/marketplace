"""Read-only InvenTree REST adapter.

Contract evidence (docs/api/inventree.md): InvenTree 1.7.4 source tag and the API 570 schema
snapshot (inventree/schema export/570/api.yaml), checked 2026-12-03.

- GET /api/            -> InfoApi: server (str), version (str), instance (str), apiVersion (int)
- GET /api/user/me/    -> MeUser: username, is_staff, is_superuser, ...
- GET /api/user/me/roles/ -> Role: roles = {ruleset: [view|add|change|delete] | null}
- Authentication header: "Authorization: Token <token>"
"""

from __future__ import annotations

from collections.abc import Mapping

import httpx
from pydantic import StrictBool, StrictInt, StrictStr

from marketplace.adapters.http import HttpOptions, ReadOnlyHttpClient
from marketplace.adapters.parsing import LenientModel, parse_model
from marketplace.application.ports import InvenTreeServerInfo, InvenTreeUser
from marketplace.domain.errors import ContractError

SYSTEM = "inventree"


class _InfoApi(LenientModel):
    server: StrictStr
    version: StrictStr
    apiVersion: StrictInt
    instance: StrictStr | None = None


class _MeUser(LenientModel):
    username: StrictStr
    is_staff: StrictBool
    is_superuser: StrictBool


class _Role(LenientModel):
    roles: dict[str, list[StrictStr] | None]


class InvenTreeClient:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        options: HttpOptions,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = ReadOnlyHttpClient(
            system=SYSTEM,
            base_url=base_url,
            headers={"Authorization": f"Token {token}"},
            options=options,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def get_server_info(self) -> InvenTreeServerInfo:
        info = parse_model(_InfoApi, self._http.get_json("api/"), what="API root", system=SYSTEM)
        if info.server != "InvenTree":
            raise ContractError(
                "API root does not identify an InvenTree server; check inventree.url",
                system=SYSTEM,
            )
        return InvenTreeServerInfo(
            server=info.server,
            version=info.version,
            api_version=info.apiVersion,
            instance=info.instance,
        )

    def get_current_user(self) -> InvenTreeUser:
        user = parse_model(
            _MeUser, self._http.get_json("api/user/me/"), what="current user", system=SYSTEM
        )
        return InvenTreeUser(
            username=user.username, is_staff=user.is_staff, is_superuser=user.is_superuser
        )

    def get_roles(self) -> Mapping[str, frozenset[str]]:
        role = parse_model(
            _Role, self._http.get_json("api/user/me/roles/"), what="user roles", system=SYSTEM
        )
        return {name: frozenset(perms or ()) for name, perms in role.roles.items()}
