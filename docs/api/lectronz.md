# Lectronz API v1 contract

Last checked: **2026-12-03**, including read-only requests with the owner's store token (the
store had one draft product and no orders). The authoritative capability list is `src/marketplace/adapters/providers/lectronz/capabilities.py`
(`marketplace capabilities --provider lectronz`).

## Official documentation
Not available to us. `https://lectronz.com/api/v1/` and `/api/v1/docs`, `/api/docs` return
HTTP 401 without credentials; `/docs/api` returns 404. No public OpenAPI document was found.
**Action for the owner:** obtain the API documentation from the Lectronz seller dashboard or
support. Order fields remain unobserved until the store has at least one order.

## Runtime-verified without credentials (2026-12-03)
- Base URL `https://lectronz.com/api/v1/`, HTTPS with HSTS.
- Bearer authentication: unauthenticated requests to `/`, `/products`, `/orders` return 401 with
  `{"errors":[{"status":401,"title":"Unauthorized","detail":"Bearer authentication failed"}]}`
  (JSON:API-style error envelope). Stored as `tests/fixtures/lectronz/error_401.json`.
- An invalid token on `GET /products` also gives 401 (observed via `marketplace doctor`).

## Runtime-verified with an authenticated store token (2026-12-03)
Only `GET` requests were sent; no values were stored except sanitized fixtures.

- **List envelope:** `GET products` → `{"limit", "offset", "total_count", "products": [...]}`;
  `GET orders` → `{"limit", "offset", "total_count", "orders": [...]}` (all ints + list).
- **Pagination:** `offset`/`limit` query parameters are honoured and echoed. Default `limit` is
  20; maximum is 150 (`limit=151` → 400 `"Limit cannot be greater than 150"`); `limit=0` returns
  an empty page with `total_count`; negative `offset` → 400 `"Offset cannot be negative"`.
  Sort order is not observed.
- **Errors:** 400 and 401 use `{"errors":[{"status","title","detail"}]}`.
- **No rate-limit headers** (`X-RateLimit-*`, `Retry-After`, `Link`) on 200/400 responses.
- **Product fields observed** (types): `id` int, `store_id` int, `store_url` str, `title` str,
  `status` str (`draft` seen), `price` JSON number, `currency` str (`EUR` seen), `slug` str,
  `stock_available` int, `total_sold` int, `sku` str, `short_description` str, `description` str,
  `links` object (empty), `images` list, `weight` number, `weight_unit` str (`kg` seen),
  `hs_code` str, `merchant_pid` str, `non_standardised_manufacturer_pid` str,
  `product_options` list (empty here), `published_at` null (draft), `created_at`/`updated_at`
  ISO 8601 UTC with milliseconds (`YYYY-MM-DDTHH:MM:SS.mmmZ`), `url` str.
- **Differences from the reference model:** `merchant_pid` and
  `non_standardised_manufacturer_pid` are new (the reference's `Product(**kwargs)` would fail on
  them); `published_at` can be null; `thumbnail` and `oshwa_uid` can be absent. Our models must
  ignore unknown fields and treat these as optional.
- **Money:** prices are JSON numbers. Parse them from the raw JSON as `Decimal` (e.g.
  `json.loads(..., parse_float=Decimal)`), never via binary float.

## Evidence from the reference plugin (not verified)
`30350n/inventree_lectronz` (MIT, "Copyright 2024 Max Schlecht") at commit
`d127b7c43f2ee053bc0a81200116fd992a087ba0` (2025-10-04), file `inventree_lectronz/lectronz_v1.py`.
Its HTTP layer is InvenTree's `APICallMixin`, which sends `Authorization: Bearer <token>` and
passes `url_args` as an unencoded query string.

| Operation | Reference usage |
|---|---|
| List products | `GET products?offset=N&limit=25` → `{"products": [...]}` |
| List orders | `GET orders?offset=N&limit=25` → `{"orders": [...]}` |
| Get order | `GET orders/{id}` → order object |
| Fulfil order | `PATCH orders/{id}?status=fulfilled&tracking_code=…&tracking_url=…` |
| Errors | body contains `errors`: list of `{status, title, detail}` |

Pagination: offset/limit, stop when a page is shorter than 25. The reference also persists an
in-memory order offset, which AGENTS.md section 8 forbids relying on.

**Product fields** read by its model: `id, store_id, store_url, title, status (draft, under_review,
reviewed, active, retired, pre_order), price, currency (EUR, USD), slug, stock_available,
total_sold, sku?, short_description, description, links{documentation, code, design_files,
schematics, bom}, images, thumbnail?, weight, weight_unit, hs_code?, oshwa_uid?,
product_options[{id, name, explanation, display_order?, choices[{id, name, price,
stock_available?, sku?, weight, display_order?}]}], published_at, created_at, updated_at, url`.

**Order fields**: `id, status (payment_success, fulfilled, refunded), store_id, store_url,
customer_email, customer_phone, shipping_address, billing_address, …, items[{product_id,
product_name, product_description, sku?, price, discount?, quantity, weight, options[{name,
choice, sku?, weight}]}], currency, shipping_cost, subtotal, taxable_amount, total_tax,
tax_rate, total, fulfilled_at?, tracking_code, tracking_url, lectronz_fee, tax_collected,
discount_codes?, payment_fees?, payout?, payment{provider, reference}, created_at, updated_at,
fulfill_until, customer_note?`.

The reference parses monetary values as binary floats; this project will use `Decimal`.

## Unresolved limitations and questions
1. **Order line identity:** order items have no `id` in the reference model. Deduplication will
   need a documented deterministic fallback (e.g. order id + position + product id + option
   choices), with its collision limitations, unless the docs show stable line IDs.
2. **Option identity on orders:** order item options carry only `name`/`choice` strings, while
   product options have choice `id`s. Mapping order lines to variants by display strings is
   fragile; needs confirmation.
0. **Order schema:** unobserved — the store has no orders yet. The order and line fields below
   come only from the reference plugin. Capture a sanitized order once one exists.
3. **Full order status enum:** only `payment_success`, `fulfilled`, `refunded` are known.
   Pending, cancelled, partially-refunded states are unknown.
4. **Pagination order and stability:** sort order and behaviour under concurrent inserts are
   unknown (page size is verified: default 20, max 150); no `updated_since`-style filter is known. Offset pagination
   over a mutable list can skip or repeat orders — Phase 1 needs overlap/replay and periodic full
   reconciliation.
5. **Stock writes:** no evidence of any endpoint to set `stock_available` (product or option).
   Until verified, stock synchronization to Lectronz is **unsupported**.
6. **Fulfilment:** whether parameters belong in the query string or a JSON body, whether
   tracking is mandatory, idempotency of repeated PATCH, and partial fulfilment are unknown.
7. **Listing creation/price updates, webhooks, rate limits:** no evidence.
8. **`links` field:** present but empty on the observed product; AGENTS.md notes it may be
   missing, so our models must treat it (and its keys) as optional.
9. **Token scopes:** whether a token can be restricted to read-only is unknown.
10. **Multiple stores:** whether one token can access several stores (`store_id`) is unknown.

## Adapter behaviour
`LectronzReader.list_listings()` pages through `GET products` with `limit=100` until
`offset >= total_count` (at most 200 pages), checks that the echoed `offset` matches, rejects
missing or mistyped critical fields (`id`, `title`, `status`, `price`, `currency`,
`stock_available`), ignores unknown fields, and warns if `total_count` changes, a page is empty
early, or an id repeats. Product options become variants with ids scoped as
`<product id>.<choice id>` (the option model itself is unverified).

`LectronzReader.probe()` sends `GET products?offset=0&limit=1` and `GET orders?offset=0&limit=1`,
validates the envelopes and returns counts only. Order contents (personal data) are discarded
immediately and never logged.
