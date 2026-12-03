# Provider capability matrix

States: **supported_verified** · **documented_unverified** · **unsupported** · **unknown**.
Writes are refused unless `supported_verified` (`CapabilityMatrix.require_write`). The source of
truth is code: run `marketplace capabilities --json`.

## Lectronz v1 (checked 2026-12-03)

| Feature | Kind | State | Evidence / notes |
|---|---|---|---|
| list_listings | read | **supported_verified** | authenticated: `GET products` → `{limit, offset, total_count, products[]}` |
| list_orders | read | documented_unverified | envelope verified (`orders[]`); no orders yet, so order fields unobserved |
| get_order | read | documented_unverified | reference plugin: `GET orders/{id}` |
| get_inventory | read | **supported_verified** | `product.stock_available` (integer) |
| pagination | property | **supported_verified** | offset/limit + `total_count`; default 20, max 150; ordering and stability unknown |
| stable_listing_ids | property | documented_unverified | `product.id` is an integer; stability across edits unobserved |
| stable_variant_ids | property | documented_unverified | `choices[].id`; orders carry only option strings |
| stable_order_line_ids | property | unknown | no `id` on order items in reference model |
| incremental_order_retrieval | property | unknown | no updated-since filter evidenced |
| variant_stock | read | documented_unverified | `choices[].stock_available` (optional) |
| refund_status | read | documented_unverified | status `refunded` |
| cancellation_status | read | unknown | — |
| webhooks | — | unknown | — |
| rate_limit_headers | — | unknown | none seen on 200/400 responses |
| set_inventory | write | unknown | — |
| fulfill_shipment | write | documented_unverified | reference: `PATCH orders/{id}` status=fulfilled + tracking (not implemented) |
| partial_fulfillment | write | unknown | — |
| tracking | write | documented_unverified | `tracking_code`, `tracking_url` |
| publish_listing | write | unknown | — |
| update_price | write | unknown | — |

Also runtime-verified: Bearer authentication and the `{"errors":[{status,title,detail}]}` error
envelope (401, 400).

## Tindie, Shopify
Not started (Phase 3). No capabilities are claimed.
