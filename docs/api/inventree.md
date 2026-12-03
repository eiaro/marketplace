# InvenTree API contract (target: 1.7.4 / API 570)

Last verified: **2026-12-03**. Only items marked *verified* are relied on by code.

## Sources
| Source | What it established |
|---|---|
| GitHub releases, `inventree/InvenTree` | 1.7.4 exists (released 24 Nov 2026); latest stable is 1.7.5 (01 Dec 2026) |
| `src/backend/InvenTree/InvenTree/api_version.py` @ tag `1.7.4` | `INVENTREE_API_VERSION = 570` (master: 590) |
| `inventree/schema` `export/570/api.yaml` (OpenAPI 3.0.3, `info.version: '570'`, sha256 `2437e90db2f73a5fbac9585eb683421ca8c8710711b65f57196536e9b1b875ae`) | Paths, components and security schemes below |
| Source @ `1.7.4`: `InvenTree/api.py` (InfoView), `users/api.py`, `users/serializers.py`, `users/ruleset.py`, `order/status_codes.py` | Field semantics, staff-only fields, role format, status codes |
| docs.inventree.org/en/stable/api/ (and `/api/schema/`) | Token header format, token issuance, pagination |
| Read-only check of the owner's deployment (via an InvenTree read-only connector) | Server reports version `1.7.4`, API `570` |

## Used by Phase 0 code (verified)
| Call | Contract |
|---|---|
| Auth header | `Authorization: Token <token>` (schema `tokenAuth`: "required prefix \"Token\"") |
| `GET /api/` | `InfoApi`: `server` (str, `"InvenTree"`), `version` (str), `instance` (str), `apiVersion` (int), … Staff-only fields (`system_health`, `database`, `platform`, `installer`, `target`, `django_admin`) are `null` for non-staff |
| `GET /api/user/me/` | `MeUser`: `pk`, `username`, `is_staff`, `is_superuser`, `is_active`, `groups`, …; `?roles=true` adds roles |
| `GET /api/user/me/roles/` | `Role`: `roles` = `{ruleset: ["view","add","change","delete"] \| null}`; rule sets: `admin, part_category, part, pricing, bom, stock_location, stock, build, purchase_order, sales_order, return_order, transfer_order` |

| `GET /api/part/{id}/` | `Part`: `pk`, `full_name`, `IPN` (nullable), `active`, `salable`, `virtual`, `units` (nullable; `""` seen as empty) … Unknown id → 404. Verified live 2026-12-03 (read of one existing and one missing part). |

## Known for later phases (present in schema; semantics not yet verified)
- Pagination: `limit`/`offset`; response `{count, next, previous, results}`. Default/maximum page size not documented.
- Paths exist: `/api/part/`, `/api/stock/`, `/api/stock/location/`, `/api/order/so/` (filters include `status`, `updated_after`, `updated_before`, `ordering`, `search`), `/api/order/so-line/`, `/api/order/so-allocation/`, `/api/order/so/{id}/allocate/`, `/api/order/so/shipment/`, `/api/order/so/status/`.
- `SalesOrderStatus` @ 1.7.4: PENDING=10, IN_PROGRESS=15, SHIPPED=20, ON_HOLD=25, COMPLETE=30, CANCELLED=40, LOST=50, RETURNED=60. Open group: 10, 25, 15, 20. Prefer reading them at runtime from `/api/order/so/status/` over hard-coding.
- Changelog notes: v466 shipment-complete returns a task ID (asynchronous); v495 added SO auto-allocate and bulk-delete of allocations; v555 added `contact` to shipments; v562 moved sale pricing to `/api/pricing/`.
- Token issuance: `GET /api/user/me/token/?name=…` with Basic auth (can be disabled; MFA users must create tokens in the UI). Tokens are v2 (hashed) since 1.6.0; rotating `SECRET_KEY` invalidates them.

## Open questions (before Phase 1 writes)
1. Exact allocation request body and whether allocation is atomic per line.
2. Shipment completion semantics (async task) and how to confirm completion reliably.
3. Which stock quantity field reflects allocations (`quantity` vs. `allocated` on stock items/parts) — must be verified against 570 serializers.
4. Minimum role set for the service account (expected: view on part/stock/stock_location; view/add/change on sales_order).
5. Whether `updated_after` on sales orders is suitable for incremental reconciliation.
