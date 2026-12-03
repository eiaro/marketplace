# Lectronz API v1 contract

Last checked: **2026-12-03**. **No capability is runtime-verified against an authenticated
account.** The authoritative capability list is `src/marketplace/adapters/providers/lectronz/capabilities.py`
(`marketplace capabilities --provider lectronz`).

## Official documentation
Not available to us. `https://lectronz.com/api/v1/` and `/api/v1/docs`, `/api/docs` return
HTTP 401 without credentials; `/docs/api` returns 404. No public OpenAPI document was found.
**Action for the owner:** obtain the API documentation from the Lectronz seller dashboard or
support, and supply an API token for an approved store so the read contract can be verified.

## Runtime-verified without credentials (2026-12-03)
- Base URL `https://lectronz.com/api/v1/`, HTTPS with HSTS.
- Bearer authentication: unauthenticated requests to `/`, `/products`, `/orders` return 401 with
  `{"errors":[{"status":401,"title":"Unauthorized","detail":"Bearer authentication failed"}]}`
  (JSON:API-style error envelope). Stored as `tests/fixtures/lectronz/error_401.json`.
- An invalid token on `GET /products` also gives 401 (observed via `marketplace doctor`).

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
3. **Full order status enum:** only `payment_success`, `fulfilled`, `refunded` are known.
   Pending, cancelled, partially-refunded states are unknown.
4. **Pagination order and stability:** sort order, maximum `limit`, and behaviour under
   concurrent inserts are unknown; no `updated_since`-style filter is known. Offset pagination
   over a mutable list can skip or repeat orders — Phase 1 needs overlap/replay and periodic full
   reconciliation.
5. **Stock writes:** no evidence of any endpoint to set `stock_available` (product or option).
   Until verified, stock synchronization to Lectronz is **unsupported**.
6. **Fulfilment:** whether parameters belong in the query string or a JSON body, whether
   tracking is mandatory, idempotency of repeated PATCH, and partial fulfilment are unknown.
7. **Listing creation/price updates, webhooks, rate limits:** no evidence.
8. **`links` field:** required by the reference model but AGENTS.md notes it may be missing;
   our models must treat it as optional.
9. **Token scopes:** whether a token can be restricted to read-only is unknown.
10. **Multiple stores:** whether one token can access several stores (`store_id`) is unknown.

## Phase 0 adapter behaviour
`LectronzReader.probe()` sends `GET products?offset=0&limit=1` and `GET orders?offset=0&limit=1`,
validates the envelopes and returns counts only. Order contents (personal data) are discarded
immediately and never logged.
