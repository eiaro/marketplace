# Provider capability matrix

States: **supported_verified** · **documented_unverified** · **unsupported** · **unknown**.
Writes are refused unless `supported_verified` (`CapabilityMatrix.require_write`). The source of
truth is code: run `marketplace capabilities --json`.

## Lectronz v1 (checked 2026-12-03)

| Feature | Kind | State | Evidence / notes |
|---|---|---|---|
| list_listings | read | documented_unverified | reference plugin: `GET products`, envelope `products` |
| list_orders | read | documented_unverified | reference plugin: `GET orders`, envelope `orders` |
| get_order | read | documented_unverified | reference plugin: `GET orders/{id}` |
| get_inventory | read | documented_unverified | `product.stock_available` |
| pagination | property | documented_unverified | offset/limit; max size, ordering and stability unknown |
| stable_listing_ids | property | documented_unverified | `product.id` |
| stable_variant_ids | property | documented_unverified | `choices[].id`; orders carry only option strings |
| stable_order_line_ids | property | unknown | no `id` on order items in reference model |
| incremental_order_retrieval | property | unknown | no updated-since filter evidenced |
| variant_stock | read | documented_unverified | `choices[].stock_available` (optional) |
| refund_status | read | documented_unverified | status `refunded` |
| cancellation_status | read | unknown | — |
| webhooks | — | unknown | — |
| rate_limit_headers | — | unknown | — |
| set_inventory | write | unknown | — |
| fulfill_shipment | write | documented_unverified | reference: `PATCH orders/{id}` status=fulfilled + tracking (not implemented) |
| partial_fulfillment | write | unknown | — |
| tracking | write | documented_unverified | `tracking_code`, `tracking_url` |
| publish_listing | write | unknown | — |
| update_price | write | unknown | — |

Runtime-verified (unauthenticated): Bearer authentication and the error envelope format.

## Tindie, Shopify
Not started (Phase 3). No capabilities are claimed.
