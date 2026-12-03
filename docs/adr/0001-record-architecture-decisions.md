# ADR-0001: Record architecture decisions

- Status: Accepted
- Date: 2026-12-03

## Context
AGENTS.md requires consequential choices to be recorded rather than silently changed, and lists
decisions that need owner approval (section 18).

## Decision
Keep numbered ADRs in `docs/adr/`. Each states status, date, context, decision and
consequences. Decisions that need owner approval stay **Proposed** until approved; changes to an
accepted decision get a new ADR that supersedes the old one.

## Consequences
Reviewers can trace why the code is shaped as it is. Proposed ADRs make open questions visible.
