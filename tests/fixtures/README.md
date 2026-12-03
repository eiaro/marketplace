# Test fixtures

Every fixture states its provenance. No fixture contains secrets or personal data.

| File | Provenance |
|---|---|
| `inventree/api_root_570.json` | Synthetic. Shape derived from the `InfoApi` component of the InvenTree API 570 schema snapshot (`inventree/schema`, `export/570/api.yaml`, sha256 `2437e90d…75ae`), with staff-only fields null as for a non-staff token. Values are placeholders. |
| `inventree/user_me_570.json` | Synthetic, from the `MeUser` schema component (API 570). |
| `inventree/user_roles_570.json` | Synthetic, from the `Role` schema component and `users/serializers.py::get_user_roles` at tag 1.7.4 (`{ruleset: [view, add, change, delete] \| null}`). |
| `lectronz/error_401.json` | **Observed** response body of `GET https://lectronz.com/api/v1/products` without credentials, 2026-12-03. Contains no personal data. |
| `lectronz/products_page.json`, `lectronz/orders_page.json` | Synthetic. Envelope keys (`products`, `orders`) come from the reference plugin `inventree_lectronz@d127b7c`; record fields are placeholders, not real data. Replace with sanitized real captures once an approved account is available. |
