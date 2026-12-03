# ADR-0005: License and project name

- Status: License **Accepted** (owner approval, 2026-12-03); project name **Proposed**
- Date: 2026-12-03

## Context
AGENTS.md proposed MIT "subject to repository owner approval" and left the final project name
open. The reference project `30350n/inventree_lectronz` is MIT-licensed
("Copyright 2024 Max Schlecht", checked at commit `d127b7c43f2ee053bc0a81200116fd992a087ba0`).

## Decision: license
The project is licensed under MIT (`LICENSE`, `license = "MIT"` in `pyproject.toml`).
No code from the reference plugin has been copied; its API usage was studied as evidence only.
If code is adapted later, preserve its copyright notice and record provenance.

## Proposal: name (needs owner approval)
Working distribution/import name `marketplace` (as in AGENTS.md). It is generic and likely taken
on PyPI; choose a distinctive name (without implying affiliation with InvenTree, Lectronz,
Tindie or Shopify) before any package publication. Until then `pyproject.toml` keeps the
`Private :: Do Not Upload` classifier.

## Consequences
The source may be published under MIT. Package publication remains blocked on the name.
