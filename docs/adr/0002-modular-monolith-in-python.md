# ADR-0002: Modular monolith in Python

- Status: Accepted (owner instruction to establish the Python project, 2026-12-03)
- Date: 2026-12-03

## Context
The repository had no code. AGENTS.md proposes Python because of the InvenTree ecosystem, the
MIT-licensed Lectronz reference plugin and mature API tooling, and asks for this to be confirmed
in an ADR before the stack is introduced. Go was the named alternative.

## Decision
- One Python application deployed as one container, structured as a modular monolith:

  ```text
  src/marketplace/
    domain/        pure values and policies; stdlib only
    application/   use cases and ports (typing.Protocol); no HTTP, CLI or DB imports
    adapters/
      http.py        shared read-only HTTP client (ADR-0007)
      parsing.py     external payload validation
      inventree/     InvenTree REST adapter
      providers/lectronz/  Lectronz adapter and capability matrix
    config/        validated settings (ADR-0004)
    runtime/       logging (later: scheduler, locking, startup/shutdown)
    cli/           Typer entry point; composition root and formatting only
  ```
- Dependencies point inwards: `cli -> application -> domain`, `adapters -> application ports`.
  `tests/test_architecture.py` enforces the import rules for `domain` and `application`.
- `persistence/` and `runtime/` scheduling are added in Phase 1; `mcp/` only in Phase 4.
- One worker; no horizontal scaling without explicit durable locking.

## Consequences
- Domain logic is testable without network or database; adapters are swappable per provider.
- Application ports currently use small dataclasses; pydantic stays in adapters/config.
- Go is not pursued; revisiting requires a superseding ADR.
