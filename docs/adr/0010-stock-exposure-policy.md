# ADR-0010: Stock exposure — share-based quotas

- Status: Accepted (owner decision, 2026-12-03)
- Date: 2026-12-03

## Context
One physical stock pool (an InvenTree part) can be sold through several listings and pack
sizes. Publishing the full stock on every listing multiplies the exposed demand
(AGENTS.md section 7). The owner chose conservative quotas by default, with the ability to
deliberately expose more than the physical stock in the future.

## Decision
- Each active listing mapping has a `share_percent` (Decimal, > 0) of its part's sellable units.
- Quota for a listing: `packs = floor(floor(available × share_percent / 100) / units_per_pack)`.
  Rounding is always down, so the exposed units of a listing never exceed its share.
- **Exposure limit:** the sum of `share_percent` over the active mappings of a part must not
  exceed `policy.exposure.max_percent` (default **100**, i.e. never more than the physical
  stock). Raising it above 100 is an explicit, documented over-commit setting (bounded to
  1000 %) for owners who accept the risk of overselling; it can later be overridden per part.
- The limit is enforced when a mapping is added or changed (refused with an actionable message)
  and again when quotas are computed (a pool that violates it gets zero quotas and an exception).
- Negative availability is clamped to zero and reported. A **failed** stock read is never
  treated as zero: the pool is skipped (no listing update) and reported (AGENTS.md section 7).
- New mappings default to `share_percent = 100`, so a second mapping of the same part must state
  its share explicitly (the default would exceed 100 %).

## Consequences
With the default limit, oversell is impossible from quota arithmetic alone (external checkouts
can still race with updates). Over-commit is visible in configuration and in `mapping list`.
