# Test fixtures

Every fixture states its provenance. No fixture contains secrets or personal data.

| File | Provenance |
|---|---|
| `inventree/api_root_570.json` | Synthetic. Shape derived from the `InfoApi` component of the InvenTree API 570 schema snapshot (`inventree/schema`, `export/570/api.yaml`, sha256 `2437e90d…75ae`), with staff-only fields null as for a non-staff token. Values are placeholders. |
| `inventree/user_me_570.json` | Synthetic, from the `MeUser` schema component (API 570). |
| `inventree/user_roles_570.json` | Synthetic, from the `Role` schema component and `users/serializers.py::get_user_roles` at tag 1.7.4 (`{ruleset: [view, add, change, delete] \| null}`). |
| `inventree/part_570.json` | Synthetic, from the `Part` schema component (API 570); the part name is the AGENTS.md example. |
| `lectronz/error_401.json` | **Observed** response body of `GET https://lectronz.com/api/v1/products` without credentials, 2026-12-03. Contains no personal data. |
| `lectronz/products_page.json` | **Sanitized real capture**, 2026-12-03 (`GET products?offset=0&limit=1`, owner's store). Keys, nesting, types, nulls and enum values (`status`, `currency`, `weight_unit`) are real; every other value is a placeholder. |
| `lectronz/orders_page.json` | **Observed** envelope of `GET orders?offset=0&limit=1` (the store had no orders). |
| `lectronz/error_400_limit.json` | **Observed** response body of `GET products?limit=151`, 2026-12-03. |
