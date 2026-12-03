# ADR-0005: License and project name

- Status: **Proposed — requires owner approval**
- Date: 2026-12-03

## Context
AGENTS.md proposes MIT "subject to repository owner approval" and leaves the final project name
open. The reference project `30350n/inventree_lectronz` is MIT-licensed
("Copyright 2024 Max Schlecht", checked at commit `d127b7c43f2ee053bc0a81200116fd992a087ba0`).

## Proposal
- License: MIT. Until approved, `pyproject.toml` declares no license and carries the
  `Private :: Do Not Upload` classifier; no `LICENSE` file is added.
- Name: working distribution/import name `marketplace` (as in AGENTS.md). It is generic and
  likely taken on PyPI; choose a distinctive name (without implying affiliation with InvenTree,
  Lectronz, Tindie or Shopify) before any publication.
- No code from the reference plugin has been copied. Its API usage was studied as evidence only.
  If code is adapted later, preserve its copyright notice and record provenance.

## Consequences
Packaging and release work is blocked on this decision.
