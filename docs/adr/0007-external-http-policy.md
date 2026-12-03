# ADR-0007: External HTTP and error-classification policy

- Status: Accepted
- Date: 2026-12-03

## Decision
All external calls go through `adapters/http.py`:
- TLS verification always on; explicit connect/read timeouts from configuration.
- Redirects are **not** followed, so a credential is never forwarded to another host.
- Errors are classified as `transient` (timeouts, transport errors, 429, 5xx), `permanent`
  (other 4xx, including 401/403, flagged as authentication failures), `conflict` (409) or
  `unknown_outcome` (reserved for writes).
- Only idempotent reads are retried: bounded attempts, exponential backoff with full jitter,
  `Retry-After` honoured up to a configured cap. Authentication failures are never retried.
- Unknown response fields are ignored; missing or mistyped critical fields raise `ContractError`.
  Error messages name fields but never echo payload values.
- Phase 0: the client exposes only `get_json`. A test fails if any HTTP write call appears in
  `src/`. Write support (Phase 1) must add explicit operation journalling and must not reuse the
  read retry loop for non-idempotent requests.

## Consequences
Behaviour is uniform across providers and testable with `httpx.MockTransport`.
