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
from marketplace.application.ports import InvenTreePart, InvenTreeServerInfo, InvenTreeUser
from marketplace.domain.errors import ContractError, IntegrationError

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


class _Part(LenientModel):
    pk: StrictInt
    full_name: StrictStr
    IPN: StrictStr | None = None
    active: StrictBool
    salable: StrictBool
    virtual: StrictBool
    units: StrictStr | None = None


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

    def get_part(self, part_id: int) -> InvenTreePart | None:
        """GET /api/part/{id}/ (schema 570 `Part`). Returns None on HTTP 404."""
        if isinstance(part_id, bool) or not isinstance(part_id, int) or part_id <= 0:
            raise ValueError("part_id must be a positive integer")
        try:
            payload = self._http.get_json(f"api/part/{part_id}/")
        except IntegrationError as error:
            if error.status_code == 404:
                return None
            raise
        part = parse_model(_Part, payload, what="part", system=SYSTEM)
        if part.pk != part_id:
            raise ContractError(f"requested part {part_id} but received {part.pk}", system=SYSTEM)
        return InvenTreePart(
            pk=part.pk,
            full_name=part.full_name,
            ipn=part.IPN or None,
            active=part.active,
            salable=part.salable,
            virtual=part.virtual,
            units=part.units or None,
        )
