# ADR-0003: Tooling and dependencies

- Status: Accepted, except the supported Python range, which is Proposed
- Date: 2026-12-03

## Decision
| Concern | Choice | Reason |
|---|---|---|
| Environment and lockfile | `uv` (`uv.lock`, committed) | Fast, reproducible, single tool; `uv sync --locked` in CI |
| Build backend | `hatchling` | Standard PEP 517 backend, no plugins needed |
| HTTP client | `httpx` | Small, typed, explicit timeouts, built-in `MockTransport` for tests (no extra mock library) |
| Validation | `pydantic` v2 | Typed config and external payload validation with field-level errors |
| CLI | `typer` | Required by AGENTS.md |
| Tests | `pytest` | Required by AGENTS.md |
| Lint/format | `ruff` (incl. bandit `S` rules) | One fast tool for lint and format |
| Types | `mypy --strict` with the pydantic plugin | Catch contract errors early |
| TOML | stdlib `tomllib` | No dependency needed |

Runtime dependencies are limited to httpx, pydantic and typer. No frontend build chain.

**Proposed (needs owner approval):** support Python 3.11–3.14 (CI matrix); develop on 3.13
(`.python-version`). 3.11 is the oldest release still receiving security fixes in December 2026.

## Consequences
CI actions are referenced by major tag (`actions/checkout@v4`, `astral-sh/setup-uv@v6`); pin
them to verified commit SHAs before the first release. Dependabot proposes updates; they are not
merged blindly.
