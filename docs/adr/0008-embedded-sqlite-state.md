# ADR-0008: Embedded SQLite for integration state

- Status: Accepted (owner approval, 2026-12-03)
- Date: 2026-12-03

## Decision
Persist mappings, external order links, checkpoints, the operation journal and the error queue
in SQLite (stdlib `sqlite3`, WAL mode) on a persistent volume, with versioned migrations and
documented backup/restore. Short transactions only; never across network calls. PostgreSQL only
if multi-instance operation is ever justified. No Redis or message broker.

Implementation choices:
- Hand-written, numbered SQL migrations applied in order; the schema version is `PRAGMA
  user_version`. Migrations run only through the explicit `marketplace db upgrade --apply`
  command, never implicitly; other commands refuse to run on an outdated schema.
- `PRAGMA foreign_keys = ON`, WAL journal mode, `busy_timeout`.
- Backups use the `sqlite3` online backup API (`marketplace db backup`), safe while running.
- Personal data is not stored (ADR-0009).
