# Provider capability matrix

States: **supported_verified** · **documented_unverified** · **unsupported** · **unknown**.
Writes are refused unless `supported_verified` (`CapabilityMatrix.require_write`). The source of
truth is code: run `marketplace capabilities --json`.

## Lectronz v1 (checked 2026-12-03)

Evidence: **runtime** = observed with the owner's store token; **docs** = official reference
https://lectronz.com/api_docs (self-described work in progress). See `docs/api/lectronz.md`.

| Feature | Kind | State | Evidence / notes |
|---|---|---|---|
| list_listings | read | **supported_verified** | runtime: `GET products` → `{limit, offset, total_count, products[]}` |
| list_orders | read | documented_unverified | docs: `GET orders?status=`, oldest first; runtime: envelope only (no orders yet) |
| get_order | read | documented_unverified | docs: `GET orders/{id}` |
| get_inventory | read | **supported_verified** | runtime: `product.stock_available` (integer) |
| pagination | property | **supported_verified** | runtime: offset/limit + `total_count`, default 20, max 150; docs: orders oldest first |
| stable_listing_ids | property | documented_unverified | docs: unique `product.id`; runtime: integer |
| stable_variant_ids | property | documented_unverified | docs: unique `choices[].id`; orders carry only option text |
| stable_order_line_ids | property | **unsupported** | docs: items have no id → deterministic fallback key needed |
| incremental_order_retrieval | property | **unsupported** | docs: no updated-since filter; oldest-first order allows offset checkpoints for new orders |
| variant_stock | read | documented_unverified | docs: optional `choices[].stock_available`, `null` = unlimited |
| refund_status | read | documented_unverified | docs: `refunded` = fully refunded; no partial refunds |
| cancellation_status | read | unknown | not documented |
| webhooks | — | unknown | not documented |
| rate_limit_headers | — | unknown | not documented; none observed |
| set_inventory | write | documented_unverified | docs: `PATCH products/{id}`, `PATCH product_option_choices/{id}` with `stock_available` (not implemented) |
| fulfill_shipment | write | documented_unverified | docs: `PATCH orders/{id}` JSON `{status, tracking_code, tracking_url}` (not implemented) |
| partial_fulfillment | write | unknown | not documented |
| tracking | write | documented_unverified | docs: required when `shipping_is_tracked` |
| publish_listing | write | **unsupported** | docs: no product create endpoint |
| update_price | write | **unsupported** | docs: product PATCH limited to `stock_available` |

## Tindie, Shopify
Not started (Phase 3). No capabilities are claimed.
