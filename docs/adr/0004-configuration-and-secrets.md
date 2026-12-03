# ADR-0004: Configuration and secrets

- Status: Accepted
- Date: 2026-12-03

## Decision
- Nonsecret settings: one TOML file (stdlib `tomllib`), `schema_version = 1`.
  Path precedence: `--config` > `$MARKETPLACE_CONFIG` > `./marketplace.toml`.
- Unknown keys are rejected at every level (`extra="forbid"`), so a misspelled or unsupported
  safety setting (`writes = true`, `verify_tls = false`) is an error, not a silent no-op.
- Secrets never live in the file. Each credential names an environment variable (`token_env`) and
  optionally a mounted file (`token_file`); a configured file takes precedence. Secrets are held as
  `SecretStr` and never printed by `config show`, `doctor` or error messages. Validation errors
  name fields but never echo input values.
- Phase 0 accepts only `policy.mode = "read-only"`. Write workflows will be enabled individually
  by new, explicit settings in later phases.
- Multiple stores: `[[stores]]` with a unique scoped `id`; each store must use its own credential.
- TLS: `https` required for InvenTree unless `allow_insecure_http = true` is set explicitly for a
  trusted private network. TLS verification cannot be disabled; a custom CA may be given via
  `ca_bundle`. Lectronz uses a fixed `https://lectronz.com/api/v1/` base URL (no SSRF surface).
- Environment variables do not override nonsecret settings (one source of truth).

## Consequences
Operators get early, precise errors. Adding a setting requires a schema change and test.
`allow_insecure_http` is a documented deviation from "TLS everywhere" for Docker-internal
networks; it is off by default.
