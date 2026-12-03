# Changelog

All notable changes are documented here. Versioning will follow SemVer once released.

## [Unreleased]

### Added
- Lectronz contract verified with an authenticated store token (read-only): list envelope, pagination limits, product fields; sanitized real product fixture.
- MIT license (owner approval 2026-12-03, ADR-0005).
- Phase 0 foundation: Python project (uv, ruff, mypy, pytest), CI and Dependabot configuration.
- ADRs 0001–0008 (0005 and 0008 proposed).
- Validated TOML configuration with env/file secrets; read-only policy only.
- Read-only HTTP client (TLS, timeouts, no redirects, bounded backoff for reads, error classes).
- InvenTree adapter: server info/API version, current user, roles (API 570).
- Lectronz adapter: read-only connectivity probe; capability matrix with evidence.
- CLI: `doctor`, `config validate`, `config show`, `capabilities`, `version`.
- API contract documentation for InvenTree 1.7.4 and Lectronz v1.
