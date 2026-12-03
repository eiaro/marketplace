# Configuration

See `config.example.toml` (placeholders only) and ADR-0004.

## Locations and precedence
1. `--config PATH`
2. `$MARKETPLACE_CONFIG`
3. `./marketplace.toml`

Nonsecret settings come only from the file. Credentials come only from environment variables
or mounted files.

## Settings
| Key | Required | Default | Notes |
|---|---|---|---|
| `schema_version` | yes | — | must be `1` |
| `inventree.url` | yes | — | server base URL without `/api`; https unless `allow_insecure_http` |
| `inventree.token_env` | no | `MARKETPLACE_INVENTREE_TOKEN` | env variable holding the token |
| `inventree.token_file` | no | — | mounted secret file; takes precedence over `token_env` |
| `inventree.allow_insecure_http` | no | `false` | only for trusted private networks |
| `inventree.ca_bundle` | no | — | PEM file for a private CA; verification cannot be disabled |
| `policy.mode` | no | `read-only` | the only accepted value; no external writes exist |
| `policy.exposure.max_percent` | no | `100` | limit for the sum of mapping shares per part (ADR-0010); above 100 deliberately over-commits; max 1000 |
| `storage.path` | no | `marketplace.db` | SQLite state database; a relative path is relative to the configuration file. Contains no personal data (ADR-0009) |
| `http.timeouts.connect` / `.read` | no | `5` / `30` s | bounds: (0, 60] / (0, 300] |
| `http.retry.max_attempts` | no | `3` | reads only; 1–10 |
| `http.retry.backoff_base_seconds` / `backoff_max_seconds` | no | `0.5` / `30` | exponential, full jitter |
| `http.retry.max_retry_after_seconds` | no | `120` | cap on honoured `Retry-After` |
| `logging.level` | no | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `logging.format` | no | `json` | `json` or `text`; stderr |
| `stores[].id` | yes | — | unique scope id, `[a-z0-9][a-z0-9_-]*` |
| `stores[].provider` | yes | — | `lectronz` |
| `stores[].enabled` | no | `true` | disabled stores are skipped |
| `stores[].token_env` | yes | — | must differ between stores |
| `stores[].token_file` | no | — | takes precedence over `token_env` |

Unknown keys anywhere are errors.

## Credentials and permissions
- **InvenTree:** create a dedicated user (not staff/superuser) in a group with *view* on
  `part`, `stock`, `stock_location` and `sales_order`. Phase 0 needs no write roles. Create a
  token in the UI (or `GET /api/user/me/token/?name=marketplace` with Basic auth).
- **Lectronz:** a seller API token (Bearer). Whether tokens can be scoped read-only is unknown.
