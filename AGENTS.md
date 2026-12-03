# AGENTS.md

## 1. Mission and scope

Build and maintain an open-source, headless marketplace integration service for InvenTree. InvenTree is the inventory and operational order-management system; marketplace providers own checkout, payment and customer-facing listings. The service connects these systems reliably without requiring custom HTML, CSS, React, WordPress or an InvenTree-native plugin.

Primary use case: small electronics/component sellers managing loose components, new-old-stock (NOS), cut tape, kits and multiple pack sizes from a shared physical inventory. The design must remain useful for other InvenTree users. Do not embed Xylon-specific business rules, hostnames or credentials in reusable code.

Initial provider: Lectronz. Add Tindie and Shopify only after verifying their current API capabilities and establishing a working baseline. This is a proposed independent service, not an existing implementation or an official InvenTree project.

### Priority order

1. Correct inventory and order state; prevent data loss and unintended external writes.
2. Reliable, recoverable synchronization and auditable operations.
3. Compatibility through documented APIs and low maintenance burden.
4. A useful CLI and clear documentation.
5. Additional providers, optional MCP and optional native UI integration.

Avoid speculative abstractions, premature microservices and features that do not serve a demonstrated workflow.

## 2. Instructions for coding agents

- Read this file, the README, relevant ADRs, existing tests and nearby implementation before modifying code. More specific nested AGENTS.md files may refine local conventions.
- Inspect the repository before assuming any proposed directory, command or dependency exists. Preserve established conventions unless an explicit migration is approved.
- For nontrivial changes, identify the affected workflow, API contract, failure modes and test plan. Keep changes narrowly scoped and reviewable.
- Prefer correcting root causes and adding regression tests over workarounds. Do not silently suppress exceptions or weaken assertions to make tests pass.
- Never invent API routes, fields, event names, permissions, provider behavior or supported versions. Verify against official versioned documentation, schemas or sanitized fixtures. Record sources and verification dates.
- Do not perform live provider writes, publish listings, send messages, change stock, fulfill orders, deploy services, push commits, create PRs or publish packages without explicit authorization for that action. Tests use mocks or explicitly approved isolated sandboxes.
- Do not overwrite unrelated changes, reset user work, rewrite history, or introduce broad refactors incidentally.
- Update relevant documentation, configuration examples, migrations and tests in the same change. Report what changed, tests actually run, remaining uncertainties and any operational migration steps.
- Never claim a feature works against a real service merely because a mocked test passes. Mark unverified capabilities as such.

## 3. Architecture and technology defaults

Use a modular monolith deployed as one standalone container. Python is the proposed default because of the existing InvenTree ecosystem, Lectronz reference implementation and mature API tooling. Confirm or amend this decision in an ADR before introducing the initial application stack. Use supported Python versions and pin dependencies through a lockfile. Prefer standard library facilities, typed models, a small HTTP client, Typer for CLI and pytest for tests. Avoid a frontend build chain.

```text
InvenTree (documented REST API)
           |
   InvenTree adapter
           |
  Application / domain services
  Mapping | Orders | Stock | Reconciliation | Fulfillment
           |
  Durable state / operation journal / scheduler
           |
  Provider adapters: Lectronz | Tindie | Shopify

  CLI / optional MCP / optional thin UI -> application services
```

Suggested repository structure (adapt to actual repository):

```text
src/marketplace/
  domain/             # Entities, values, policies, invariants
  application/        # Use cases and ports; orchestration
  adapters/
    inventree/        # REST client, API mapping and version handling
    providers/
      lectronz/       # Client, mapping and verified capabilities
      tindie/         # Future
      shopify/        # Future
    persistence/      # Durable mappings, checkpoints, operation journal
  cli/                # Commands and formatting
  config/             # Validated settings
  runtime/            # Scheduler, locking, startup, shutdown
  mcp/                # Optional, later
tests/                # Unit, contract, integration, regression
docs/                 # ADRs, provider matrix, runbooks
deploy/               # Container and Compose examples
```


Domain code must not import HTTP clients, CLI framework, ORM infrastructure, provider SDKs or InvenTree internals. Adapters translate external schemas into explicit internal models; application services implement workflows. CLI, MCP and any future UI call the same application services. Do not duplicate business logic in entry points. Start with a single worker; horizontal scaling requires explicit coordination and durable locking.

Use an embedded durable database such as SQLite for a single-instance deployment, with transactions, migrations, persistent volume and backup support. Treat PostgreSQL as a future option if multi-instance requirements justify it. Do not add Redis, a message broker or a separate database service by default. Database state is integration metadata, not a second inventory ERP.

## 4. Sources of truth and ownership

| Data | Authority | Integration behavior |
|---|---|---|
| Internal part identity, physical stock and allocations | InvenTree | Read and use approved order/allocation APIs |
| Catalog attributes and intended sales pricing | InvenTree | Publish only explicit supported mappings and approved changes |
| External listing identifiers, checkout and paid amounts | Marketplace | Preserve external IDs, currency, original order values |
| External payment/refund status | Marketplace | Reconcile; never initiate money movement by default |
| Packing and physical shipments | InvenTree | Propagate confirmed shipment details when supported |
| Mapping, checkpoints, retries and audit state | Service | Durable, backed up and recoverable |

Do not implement indiscriminate bidirectional synchronization. Define ownership field by field. Historical sales prices are immutable snapshots except explicit corrections; changing a catalog price must not rewrite existing orders. Keep marketplace fees, collected tax, shipping and payout distinct. The service is not an accounting or tax-compliance engine.

## 5. Identity and product mapping

- Use immutable internal IDs and scoped external IDs: provider + account/store + resource type + external ID. Never use display names or SKU alone as a primary identity.
- Store explicit mapping between InvenTree Part ID and provider listing/variant ID, with a positive integer units-per-pack, active flag and optional channel policy. SKU/IPN/MPN are lookup aids, not necessarily unique identities.
- Require explicit approval of new or ambiguous matches. No fuzzy matching that mutates inventory or orders. Missing mappings must enter a visible exception queue.
- Support one physical part sold through several listings and pack sizes; one listing can later map to multiple component requirements (kits). Do not confuse a pack of identical parts with a manufactured assembly/BOM.
- Preserve manufacturer and MPN, package, condition, lot/date code and packaging information where available; do not merge materially distinct lots implicitly. Reserve stock only from eligible locations, conditions and lots according to explicit configuration.
- Version mapping changes or snapshot the mapping on imported orders, so later catalog edits cannot change historical quantities. Block deletion of mappings needed by active orders or retain their history.

Example: AT90S1200-4SI, InvenTree Part 123, 50 physical units. A five-pack listing maps to 5 units per pack. An order for 2 packs requires 10 physical units. Price per physical unit in the sales order is derived from the pack price using exact decimal arithmetic and a documented rounding/remainder policy; retain original pack price and quantity for reconciliation. Never multiply pack price by physical quantity.

## 6. Provider contract

Provider adapters expose small typed operations (names are illustrative): list listings, get/list orders, get inventory, set inventory, fulfill shipment, and optionally publish or update catalog. Separate read operations from writes. Define capabilities per provider/account/API version, not a blanket assumption that every provider can perform every operation.

Capability states: supported and verified; documented but not runtime-verified; unsupported; unknown. Unsupported or unknown writes fail closed with an actionable diagnostic. Document support for variant stock, pagination, stable IDs, incremental order retrieval, cancellation/refunds, partial fulfillment, tracking and webhooks independently. Never fake a successful response.

- Lectronz: first implementation. Verify official API documentation at https://lectronz.com/api/v1/ or the official documentation linked from Lectronz. The reference plugin implements product/order reads and fulfillment; stock writes must be checked against the current contract. Do not assume listing creation or price writes are available.
- Tindie: verify official documented endpoints and permissions before implementation. Do not depend on private/internal web endpoints, browser scraping or undocumented v2 behavior by default.
- Shopify: use the supported versioned Admin GraphQL API for new development where applicable; pin a supported version, check scopes, handle userErrors and throttling. Verify exact mutation semantics, inventory location IDs and fulfillment order requirements.
- InvenTree: use documented REST API and the deployment's schema/version. Do not import internal Django models, views or frontend modules. Verify supported status transitions and allocation/shipment endpoints before writes.

Use TLS verification, explicit connect/read timeouts, bounded pagination, rate limiting, structured errors and exponential backoff with jitter. Respect Retry-After. Do not blindly retry non-idempotent writes after ambiguous outcomes. Classify errors as transient, permanent, conflict or unknown-outcome. Authentication failures must not cause a retry storm. Ignore harmless unknown response fields, but reject missing critical fields. Use stable identifiers rather than display order of options. Preserve API payload fixtures only after removing personal data and secrets.

## 7. Inventory synchronization and overselling

InvenTree owns physical quantities. Compute sellable availability from authoritative eligible stock, existing allocations, holds, safety stock and any pending external commitments not yet represented in InvenTree. Do not subtract reservations twice. Validate the actual InvenTree API semantics before using a quantity field. Negative availability is clamped to zero for listing purposes and logged as an exception.

For a listing of N identical units, theoretical pack availability is floor(eligible_available / N). For kits, use the minimum of available/required quantities across components. Use integers for discrete components and explicit Decimal-based quantities only where the domain genuinely requires them.

**Shared inventory is not independent inventory.** Publishing 50 single units and 10 five-packs simultaneously exposes 100 units of potential demand. The same issue exists across channels and variants. Polling cannot guarantee prevention of overselling.

Implement a conservative policy first: channel/listing quotas whose total physical exposure does not exceed available units, or a single active listing for a shared pool. Other policies (shared optimistic availability, safety buffers, provider-native shared pools) require explicit configuration, documentation and tests. Do not describe eventual consistency as atomic reservation across providers. Support stock reduction before increases when redistributing quotas, verify remote results and handle partial failures; external checkouts can still race with updates.

Order processing must acquire a per-stock-pool lock for local concurrency, re-read availability and use valid InvenTree allocation operations. Local locks do not lock external checkouts or manual InvenTree writes. If insufficient stock, record the conflict, alert the operator and stop further exposure according to policy; never silently allocate nonexistent stock or auto-cancel/refund a paid order.

Import external orders before publishing stock increases; if order polling is stale or failed, suppress increases for affected pools. Define explicit stale-data thresholds. Never interpret a failed stock read as zero. Emergency zeroing of listings is an explicit policy or operator action, not a default reaction to any network error.

## 8. Order import, lifecycle and fulfillment

### Import

1. Fetch orders using a verified pagination/ordering strategy; persist checkpoints only after durable processing or durable exception capture.
2. Validate store identity, payment/order state, lines, quantities, currency and external IDs.
3. Deduplicate by scoped external order ID and stable line IDs. If a provider lacks stable line IDs, document a deterministic fallback and its collision limitations.
4. Resolve mapping and pack multipliers; snapshot external monetary and quantity data.
5. Journal intended operation before external writes; create or locate the corresponding InvenTree Sales Order, lines and allocations using documented APIs.
6. Verify resulting state; record individual operation completion and advance processing checkpoint.
7. Reconcile availability and update relevant listings; notify the operator when required.

Use a durable unique constraint on scoped external order IDs. InvenTree requests are not part of a local database transaction: a crash may occur between remote success and local commit. Persist an operation ID/reference and reconcile the remote state after ambiguous outcomes before retrying. If there is no safe way to identify a prior write, stop for manual resolution. Never promise exactly-once network delivery; achieve idempotent business outcomes where supported.

Do not advance past an order that could be silently lost. Maintain overlap/replay windows where needed, process duplicate or out-of-order events safely, and run periodic full reconciliation. Do not rely solely on in-memory offsets or mutable offset pagination without a documented strategy. Missing mappings, partial imports and failed allocations remain visible and retryable; do not create duplicate line items.

### Lifecycle

Model provider and InvenTree states separately with explicit transitions. Cover paid, pending, canceled, refunded, partially shipped, shipped and unknown states as supported by each API. Import only appropriate orders by default; a historical backfill is an explicit bounded operation and must not automatically allocate already shipped stock. Do not regress completed orders on stale events. Refunds do not imply returned stock; returned inventory requires actual receipt/inspection and approved inventory action. Never auto-initiate refunds, payments or cancellations in the initial scope.

### Fulfillment

Use confirmed InvenTree shipments as the source of actual dispatch. Propagate only shipment quantities, tracking and status that are verified, supported and explicitly authorized by configured sync policy. Never mark a full order fulfilled when only a partial shipment exists unless the provider contract and actual order state justify it. If partial fulfillment is unsupported, hold for completion or require manual handling. Verify tracking requirements; avoid logging full customer details. Deduplicate shipment actions and reconcile ambiguous provider responses. A packing slip or label print is not evidence of dispatch.

## 9. Persistence, concurrency and recovery

Persist mappings, external order links, source snapshots as necessary, sync checkpoints, operation journal, error queue and timestamps in a versioned schema. Minimize personal data and define retention. Use UTC internally, timezone-aware timestamps, and Decimal for money; serialize currency explicitly using ISO codes. Never use binary float for monetary arithmetic.

Use short local transactions and durable state transitions (pending, running, succeeded, retryable, blocked, unknown-outcome). Do not hold database transactions open over network calls. Use leases/locks or an equivalent single-run policy to prevent overlapping scheduled and manual syncs. Recover expired work on startup by reconciliation, not blind replay. Respect cancellation and graceful shutdown. Back up and restore integration state; document recovery if the local database is lost. Restoring an older database must not trigger duplicate sales orders or repeat fulfillment.

## 10. CLI and day-to-day operations

The CLI is the primary administrative interface; normal picking, packing, order management and inventory changes stay in InvenTree. No custom browser UI is required for MVP.

Illustrative command contract (implement and document incrementally):

```sh
marketplace status --json
marketplace doctor
marketplace listings list --provider lectronz --unmapped
marketplace mapping add --part-id 123 --provider lectronz --listing-id 456 --units-per-pack 5
marketplace mapping list
marketplace orders list --state blocked
marketplace sync orders --provider lectronz --dry-run
marketplace sync stock --provider lectronz --dry-run
marketplace reconcile --dry-run
marketplace errors list
marketplace errors retry --id OPERATION_ID --dry-run
marketplace run
```

- Commands are proposed, not proof of implementation. Keep flags and output stable once released.
- Read-only inspection is safe by default. Mutating interactive commands preview intended writes and require explicit `--apply` (or a clearly documented confirmation policy); noninteractive invocations must not hang waiting for prompts.
- `--dry-run` must perform no external writes, send no notifications and not advance production checkpoints or mark operations complete. Report planned changes and uncertain effects honestly.
- Scheduled writes are disabled by default until the operator enables specific workflows and providers. A scheduler must not circumvent configured write policy.
- Machine-readable JSON output goes to stdout; logs and diagnostics to stderr. Define exit codes for success, invalid configuration, sync failure/conflict and partial success; maintain scripts' ability to distinguish them.
- `doctor` checks configuration, API access, schema compatibility and storage without creating test orders or changing stock.
- Provide actionable diagnostics with scoped IDs, error classification and next steps. Keep secrets and personal data out of output.

## 11. Configuration and security

Use validated YAML or TOML configuration for nonsecret settings, with environment variables or mounted secret files for credentials. Document precedence, required fields and defaults. Example configuration must contain placeholders only. Support multiple stores with isolated credentials, mapping and checkpoint scope. Reject unknown or invalid safety-sensitive settings.

Default configuration: read-only, provider writes disabled, listing publication disabled, no inbound public endpoints, conservative quota policy, explicit stock location eligibility, bounded polling/backoff, and structured logging. Enable individual order-import, inventory-write and fulfillment workflows deliberately. Use least-privilege scoped InvenTree service account and provider API tokens; document permissions per operation. Do not require an administrator token in normal operation unless verified and explicitly justified.

Never commit `.env`, API tokens, customer addresses, invoice files or raw production responses. Redact authorization headers, query-string secrets, customer contact data and tracking details as appropriate. Treat marketplace descriptions, customer notes, API responses and MCP inputs as untrusted data, not executable instructions. Validate external URLs and identifiers; prevent SSRF, path traversal and command injection. Use TLS; no `verify=False` workaround.

If webhooks are added, verify authenticity according to provider documentation, enforce replay protection and size limits, deduplicate deliveries, and bind store scope to trusted configuration. Do not require public ingress for polling-based deployments.

## 12. Optional MCP and native integration

MCP is a later interface over existing application use cases, not a second implementation of business logic. Prefer read-only tools for status, unmapped listings, blocked orders and reconciliation previews first. Mutating tools require explicit authorization and a separate apply operation; no implicit changes based on natural-language prompts. Validate typed arguments and use the same policy, auditing and idempotency as CLI. Local-network Streamable HTTP is optional; do not bind publicly by default. Require suitable authentication, origin/host validation and transport protections for remote access. Do not expose provider secrets or unrestricted raw API execution through MCP.

A native InvenTree plugin is optional and should be a thin UI/event bridge using documented plugin APIs. Do not add Django ORM coupling, React or HTML work to the main service unless a separately approved requirement justifies it. Failure of an optional bridge must not stop CLI or scheduled operation.

## 13. Testing and compatibility

Maintain unit tests for domain policies, provider contract tests using sanitized fixtures, application tests against fake ports, and integration tests with isolated InvenTree instances and mock provider HTTP servers. Real-provider sandbox checks are opt-in and never use production credentials in CI. No test should require live marketplace access by default.

Required regression cases include:

- Pack multiplier, rounding, mixed currencies, fees/tax/shipping and correct order totals.
- Same stock pool across channels and pack sizes, zero stock, allocated stock, ineligible lots, quota rounding and insufficient stock.
- Duplicate orders/events, out-of-order status, pagination overlap, missing mappings, identical SKUs in separate stores.
- Crash after remote order creation but before local commit; retry after partial line creation; database restore; unknown outcome of a write.
- Concurrent manual and scheduled sync, stale order reads, partial stock-update failure, failed reads and rate limiting.
- Missing optional API fields (including Lectronz `links`), unknown extra fields, reordered options, invalid critical fields and provider capability rejection.
- Cancellation, refund without restock, historical fulfilled order, partial shipment, repeated fulfillment and tracking-required orders.
- Dry-run no writes; disabled provider no writes; secret/PII redaction; configuration validation; role/scope denial.

CI: format/lint, type-check where configured, unit/contract tests, packaging/container build and integration smoke tests. Pin tooling and container versions for reproducibility. Use a documented supported InvenTree version matrix: initial target 1.7.4 (user deployment), then verified current stable and selected older releases. The initial target is a requirement, not a verified compatibility claim. Test newly released versions separately before declaring support; a moving tag is not a reproducible support baseline. Scheduled CI may report compatibility drift without automatically upgrading production. Prefer public REST contract tests over internal implementation snapshots.

Use dependency/security scanning and automated update proposals; do not merge changes blindly. Ensure all migrations have upgrade tests and a documented recovery/backup strategy. Measure test coverage of critical branches rather than chasing a global percentage alone.

## 14. Deployment and observability

Build an OCI container with minimal base image, non-root user, pinned dependencies, graceful shutdown, persistent state volume and secret mounts. Provide a Compose example with no unnecessary exposed ports or Docker socket access. Do not bundle an InvenTree instance in the production integration image. Use existing Docker networking and a configured InvenTree URL; do not hardcode local infrastructure.

Distinguish liveness (process alive), readiness (configuration/state usable) and provider sync health (may be degraded). A remote outage should not cause a restart loop. Track last successful sync per account/resource, backlog, blocked orders, drift, retry count, stale-data age and operation duration. Use structured logs, correlation IDs and bounded retention. Alert on persistent failures or stock/order inconsistencies, not every transient retry. Optional SMTP notifications must be deduplicated and privacy-aware.

Document first startup in read-only mode, mapping, initial reconciliation, staged enabling of writes, backups, upgrades, rollback and emergency disable of writes. Rollback application versions only when state schema compatibility is established; otherwise follow documented restore/migration procedure.

## 15. Release and community conventions

Use a clear versioning policy (SemVer recommended), CHANGELOG, supported-version matrix, provider capability matrix, contribution guide and issue templates. Publish tagged reproducible releases to GHCR or an approved registry; PyPI distribution is optional. Do not use floating image tags for recommended production installs. Document breaking changes and migration steps.

The proposed license is MIT, subject to repository owner approval. The existing `30350n/inventree_lectronz` project is MIT-licensed and may be a useful reference; verify its license at the reused revision, preserve copyright/license notices for copied or adapted code and record provenance. Do not imply endorsement or official affiliation with InvenTree, Lectronz, Tindie or Shopify. Prefer contributing generally useful fixes upstream and communicating architectural changes before creating competing forks. Avoid copying incompatible dependencies or code with unclear provenance.

Keep changes provider-neutral when they represent domain logic, and provider-specific when API semantics genuinely differ. A second verified adapter should validate abstractions before they are generalized further. Maintain small reviewable PRs with a clear problem statement, tests and compatibility notes.

## 16. Implementation roadmap and acceptance gates

### Phase 0 — Foundation and API discovery

- Confirm architecture/language/license ADRs, repository scaffold, CI and configuration.
- Verify InvenTree 1.7.4 and Lectronz API schemas, credentials/scopes, order statuses, allocation/shipment operations, stock write semantics and pagination.
- Implement read-only connectivity checks, listing/order retrieval and sanitized fixtures.

Gate: read-only CLI runs against an approved test environment; capability matrix records evidence and unknowns; no external writes.

### Phase 1 — Lectronz MVP

- Durable mapping, pack sizes, operation journal, checkpoints and error queue.
- Idempotent paid-order import, sales order/line creation and allocation; manual reconciliation and dry-run.
- Conservative single-channel stock synchronization with explicit exposure policy.
- Confirmed shipment propagation, retry/recovery, basic health/logs and container deployment.

Gate: end-to-end test of a mapped sale, allocation, shipment and stock update in isolated environment; repeat and crash-recovery tests pass; operator can disable writes and recover blocked work. Real API verification is separately recorded.

### Phase 2 — Operational hardening

- Multi-listing quotas, conflict/staleness handling, cancellations/refunds, partial shipments where supported, reconciliation and notifications.
- Backup/restore tests, compatibility CI and operator runbooks.

Gate: shared stock tests and failure-injection tests pass; unresolved conflicts are visible; no silent data loss.

### Phase 3 — Additional providers

- Implement Tindie or Shopify according to verified capability and demonstrated business value.
- Validate multi-store isolation, cross-provider quota policy, optional catalog publishing and pricing only where supported.

Gate: second provider passes shared contract tests; cross-channel oversell limitations are documented; no unsupported writes advertised.

### Phase 4 — Optional interfaces

- Read-only MCP tools, then approved mutation tools if useful.
- Optional thin native InvenTree UI/event bridge only if it solves demonstrated operator needs.

Gate: interfaces reuse application logic and preserve authorization, dry-run and audit guarantees.

## 17. Definition of done

A change is complete only when applicable behavior is implemented, safety invariants preserved, tests added or updated, checks actually run, docs/config/migrations updated, API assumptions evidenced, and operational failure/recovery behavior considered. Any skipped check or unverified live behavior must be stated in the handoff. A passing happy-path demo alone is insufficient.

## 18. Decisions requiring owner approval

The following are not settled merely by this document: final project name, Python versus Go if no code exists, license, supported Python/InvenTree versions beyond the initial target, production credentials and deployment, provider write enablement, quota allocation policy, price/tax rounding rules, customer data retention, publishing or migrating upstream code, and addition of frontend or MCP mutation capabilities. Record consequential choices as ADRs rather than silently changing scope.
