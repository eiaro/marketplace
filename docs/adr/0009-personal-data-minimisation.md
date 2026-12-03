# ADR-0009: Personal data minimisation and retention

- Status: Accepted (owner decision "as short as possible", 2026-12-03)
- Date: 2026-12-03

## Context
Marketplace orders contain names, addresses, e-mail, phone numbers, tax ids and customer notes
(docs/api/lectronz.md). AGENTS.md requires minimising personal data and defining retention.

## Decision
- **Personal data is never persisted** by this service: not in the database, logs, operation
  journal, error queue, fixtures or diagnostics. Retention period for personal data: zero.
- Order snapshots store only an explicit allow-list of non-personal fields: scoped external ids,
  status, timestamps, currency, monetary amounts, item product ids, quantities, prices,
  option name/choice text and SKUs. Anything not on the allow-list is dropped on ingestion.
- When personal data is needed for a workflow (e.g. a shipment in InvenTree), it is read from the
  source system at the moment of use and passed through without being stored.
- Free-text fields that may contain personal data (`customer_note`, message content) are not
  stored; at most a flag that they exist.
- Non-personal integration metadata (mappings, order links, checkpoints, operation journal) is
  kept as long as needed for reconciliation and audit; a pruning policy for completed operations
  is defined when the journal is implemented.

## Consequences
Database backups contain no customer data. Some diagnostics require looking up the order in
Lectronz or InvenTree. Any future need to store personal data requires a superseding ADR.
