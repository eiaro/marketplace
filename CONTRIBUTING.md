# Contributing

Read [AGENTS.md](AGENTS.md) first; it is the governing specification.

## Development
```sh
uv sync                     # creates .venv from uv.lock
uv run ruff check .         # lint
uv run ruff format .        # format
uv run mypy                 # strict type check
uv run pytest               # tests (no network access)
```

## Rules of thumb
- Never invent API routes, fields or behaviour. Record the source and date in `docs/api/` and,
  for providers, in the capability matrix.
- Tests use `httpx.MockTransport` and fixtures; no test reaches a live service by default.
  Checks against a real, approved environment are marked `@pytest.mark.live` and are not run in CI.
- Fixtures must be sanitized (no personal data, no secrets) and listed with their provenance in
  `tests/fixtures/README.md`.
- No external writes without an explicit, verified capability and owner authorization.
- Keep changes small, with tests and docs in the same change. Record consequential decisions as ADRs.
