# Changelog

All notable changes are documented here. Versioning will follow SemVer once released.

## [Unreleased]

### Added
- Phase 1 start: SQLite state database (ADR-0008) with explicit, numbered migrations
  (`db status`, `db upgrade --apply` with automatic backup of existing databases, `db backup`).
- Part ↔ listing mappings with append-only version history and no deletion
  (`mapping add` preview/`--apply`, `mapping list`, `mapping deactivate`), `listings list --unmapped`.
- Share-based exposure quotas with a configurable limit, `policy.exposure.max_percent`
  (ADR-0010); unit price from pack price, ROUND_HALF_UP to 4 dp (ADR-0011); no personal data is
  persisted (ADR-0009).
- `doctor` checks the state database schema.
- Lectronz capability matrix and contract docs updated from the official API reference
  (https://lectronz.com/api_docs): stock writes and JSON-body fulfilment documented; order line
  ids, incremental retrieval, listing creation and price updates marked unsupported.
- Lectronz contract verified with an authenticated store token (read-only): list envelope, pagination limits, product fields; sanitized real product fixture.
- MIT license (owner approval 2026-12-03, ADR-0005).
- Phase 0 foundation: Python project (uv, ruff, mypy, pytest), CI and Dependabot configuration.
- ADRs 0001–0008 (0005 and 0008 proposed).
- Validated TOML configuration with env/file secrets; read-only policy only.
- Read-only HTTP client (TLS, timeouts, no redirects, bounded backoff for reads, error classes).
- InvenTree adapter: server info/API version, current user, roles (API 570).
- Lectronz adapter: read-only connectivity probe; capability matrix with evidence.
- `marketplace listings list`: reads all listings per store with bounded pagination (page size
  100, verified maximum 150), scoped external IDs, exact Decimal prices, per-store errors
  (exit 4 on partial success) and warnings when the listing set changes during the read.
- Provider text is stripped of control characters before terminal output; output is always UTF-8
  (fixes a crash when piping non-cp1252 characters such as "Ω" on Windows).
- CLI: `doctor`, `config validate`, `config show`, `capabilities`, `version`.
- API contract documentation for InvenTree 1.7.4 and Lectronz v1.
