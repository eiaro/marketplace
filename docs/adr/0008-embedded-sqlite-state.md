# ADR-0008: Embedded SQLite for integration state

- Status: Proposed (implementation in Phase 1)
- Date: 2026-12-03

## Proposal
Persist mappings, external order links, checkpoints, the operation journal and the error queue
in SQLite (stdlib `sqlite3`, WAL mode) on a persistent volume, with versioned migrations and
documented backup/restore. Short transactions only; never across network calls. PostgreSQL only
if multi-instance operation is ever justified. No Redis or message broker.

## Open questions
Migration tool (hand-written SQL migrations vs. a library), retention of personal data in order
snapshots, and the backup mechanism (`sqlite3` online backup API vs. volume snapshots).
