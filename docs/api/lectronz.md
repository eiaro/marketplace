# Lectronz API v1 contract

Last checked: **2026-12-03**. The authoritative capability list is
`src/marketplace/adapters/providers/lectronz/capabilities.py`
(`marketplace capabilities --provider lectronz`); the table in `docs/capabilities.md` mirrors it.

## Sources (strongest first)
1. **Runtime observation with the owner's store token** (read-only `GET`s). The store had one
   draft product and no orders.
2. **Official API reference** — https://lectronz.com/api_docs with the sub-pages `errors`,
   `orders`, `products`, `product_option_choices` and `messages` ("Lectronz API Reference,
   Version 1"). It states: *"This API reference description is work in progress and is not
   guaranteed to be complete or accurate yet."* It has no example JSON, and its prose has minor
   inconsistencies (an example names order 3021 but uses `/orders/3201`).
3. **Reference plugin** `30350n/inventree_lectronz` (MIT, "Copyright 2024 Max Schlecht") at
   commit `d127b7c43f2ee053bc0a81200116fd992a087ba0`, used only where 1 and 2 are silent.

The documentation is **not** under `/api/v1/` (those URLs return 401 without a token).

## General
- Base URL `https://lectronz.com/api/v1/` (HTTPS, HSTS). Docs: "Version 1".
- Authentication: `Authorization: Bearer <API key>` *(docs; verified)*. How keys are created and
  whether they can be scoped read-only is not documented.
- JSON input requires `Content-Type: application/json` *(docs)*.
- Errors: HTTP 400–599 with `{"errors":[{"status", "title", "detail"?}]}` *(docs; verified for
  400 and 401)*.
- Rate limits: not documented; no rate-limit or `Retry-After` headers observed. The docs
  recommend `limit` ≤ 50.
- Test/sandbox mode and webhooks: not documented.

## Pagination *(verified)*
- `offset`/`limit` on all list calls; response `{"limit", "offset", "total_count", "<items>"}`.
- Default `limit` 20; maximum 150 (`limit=151` → 400 "Limit cannot be greater than 150");
  `limit=0` returns only `total_count`; negative `offset` → 400.
- **Orders are sorted oldest to newest** *(docs)*: new orders are appended, so an offset is a
  usable checkpoint for *new* orders. Status changes of older orders are not signalled; there is
  no updated-since filter, so they need periodic re-reads (e.g. with `status=`).
- Product sort order is not documented.

## Endpoints *(docs)*
| Method | Path | Notes |
|---|---|---|
| GET | `orders` | `limit`, `offset`, `status` (`payment_success`, `fulfilled`, `refunded`) |
| GET | `orders/{id}` | order object |
| PATCH | `orders/{id}` | fulfilment; JSON `{status: "fulfilled", tracking_code, tracking_url}` |
| GET | `products` | list *(verified)*; query parameters not documented beyond paging |
| GET | `products/{id}` | product object *(verified: same fields as the list; unknown id → 404)* |
| PATCH | `products/{id}` | JSON `{stock_available}` only; returns the product |
| GET | `product_option_choices/{id}` | choice object |
| PATCH | `product_option_choices/{id}` | JSON `{stock_available}`; `null` = unlimited; returns the choice |
| GET | `messages`, `messages/{id}` | order messages, newest first |
| POST | `messages`, `messages/{id}/mark_as_read` | seller messages on orders |

Not documented: order creation, cancellation, refunds, product creation/deletion, price or
other product field updates.

## Products
*Verified fields (types as observed):* `id` int, `store_id` int, `store_url`, `title`, `status`
(`draft` seen), `price` number, `currency` (`EUR` seen), `slug`, `stock_available` int,
`total_sold` int, `sku`, `short_description`, `description`, `links` (empty object), `images`,
`weight`, `weight_unit` (`kg` seen), `hs_code`, `merchant_pid`,
`non_standardised_manufacturer_pid`, `product_options` (empty), `published_at` (null for a
draft), `created_at`/`updated_at` (`YYYY-MM-DDTHH:MM:SS.mmmZ`), `url`.

*Documented in addition:* `thumbnail`?, `country_of_origin_code`?,
`standardised_manufacturer_pid`?, `oshwa_uid`?. `status` values: `draft`, `under_review`,
`reviewed` (purchasable via private link, not publicly listed), `active`, `retired`,
`pre_order` (beta). `currency`: `EUR`, `USD`. `price` is the base price excluding options;
`stock_available` excludes "further restrictions due to selected options".

*Options:* `product_options[{id, name, explanation, display_order?, choices[{id, name, price,
stock_available?, sku?, weight, display_order?}]}]`. A choice's `price` is added to or
subtracted from the product price. A choice has a stock limit only if `stock_available` is
present. Not yet observed.

Differences from the reference plugin: `merchant_pid` and the `*_manufacturer_pid` fields are
new (the reference's `Product(**kwargs)` would fail on them); `published_at` can be null.

## Orders *(docs; not yet observed)*
- `id` int; `status` `payment_success` (paid, not fulfilled) | `fulfilled` | `refunded`
  (fully refunded); `store_id`, `store_url`.
- Customer data (personal data — never logged; retention policy pending): `customer_email`,
  `customer_phone`, `shipping_address`, `billing_address` (first/last name, organization, street,
  street_extension, city, postal_code, state, country, `country_code` ISO 3166 alpha-2),
  `billing_address_same_as_shipping_address`, `customer_tax_id`, `customer_eori`?,
  `customer_legal_status` (`unspecified`, `individual`, `business`), `customer_reference`,
  `customer_note`?.
- Shipping: `shipping_method`, `shipping_is_tracked`, `shipping_weight{base, total,
  weight_unit}`, `shipping_cost`, `tax_applies_to_shipping`, `fulfill_until` (format not stated),
  `fulfilled_at`?, `tracking_code`, `tracking_url`, `ioss_number`?.
- Money (JSON numbers; parse as `Decimal`): `subtotal` (excl. tax), `taxable_amount`,
  `total_tax`, `tax_rate` (percent), `total` (amount paid), `lectronz_fee`, `tax_collected`,
  `payment_fees`?, `payout`?, `discount_codes`?, `duties{tariff?, small_package_duty?,
  small_package_handling_fee?}`?. `currency`: `EUR` only.
- `payment{provider: "stripe", reference}`; `created_at`, `updated_at` (ISO 8601 UTC).
- `items[]`: `product_id`, `product_name`, `product_description`, `sku`?, `price` (per unit,
  excl. tax), `discount`? (per unit), `quantity` int, `weight`, `hs_code`?,
  `country_of_origin_code`?, `merchant_pid`?, `non_standardised_manufacturer_pid`?,
  `standardised_manufacturer_pid`?, `options[{name, choice, sku?, weight}]`.

## Fulfilment *(docs; not implemented)*
`PATCH orders/{id}` with a JSON body `{"status": "fulfilled", "tracking_code", "tracking_url"}`.
Tracking fields are required when `shipping_is_tracked` is true. Response body, idempotency of
a repeated PATCH and partial fulfilment are not documented. The reference plugin sends these as
query parameters, which contradicts the docs; follow the docs and verify in an approved test.

## Unresolved limitations and questions
1. **Order line identity (confirmed absent):** items have no id. Deduplication needs a documented
   deterministic key, e.g. `order id + item position + product_id + sorted (option name, choice)`,
   with its limitation: if Lectronz ever reorders items, positions change.
2. **Option identity on orders:** order options carry only `name`/`choice` text, while products
   have choice `id`s. Mapping must match on text against a snapshot of the product's options and
   send ambiguous matches to the exception queue.
3. **Order schema unobserved:** no order exists yet; capture a sanitized one when possible. There
   is no sandbox: a test order is a real purchase (e.g. of a `reviewed` product via its private
   link), followed by a refund.
4. **Status changes of old orders** (fulfilled/refunded elsewhere) are only visible by re-reading.
5. **Cancellation, partial refunds, partial fulfilment, webhooks, rate limits:** not documented.
6. **Stock write semantics:** documented, but concurrency with checkouts, idempotency and the
   interaction between product and choice stock are not described. Verify in an approved test
   before Phase 1 enables writes.
7. **`links`:** documented as an object with optional keys; observed as `{}`. Treat as optional.
8. **Multiple stores per key:** not documented.

## Adapter behaviour
`LectronzReader.list_listings()` pages through `GET products` with `limit=100` until
`offset >= total_count` (at most 200 pages), checks that the echoed `offset` matches, rejects
missing or mistyped critical fields (`id`, `title`, `status`, `price`, `currency`,
`stock_available`), ignores unknown fields, and warns if `total_count` changes, a page is empty
early, or an id repeats. Product options become variants with ids scoped as
`<product id>.<choice id>`.

`LectronzReader.probe()` sends `GET products?offset=0&limit=1` and `GET orders?offset=0&limit=1`,
validates the envelopes and returns counts only. Order contents (personal data) are discarded
immediately and never logged.
