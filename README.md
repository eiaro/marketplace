# InvenTree marketplace integration (working name: `marketplace`)

A headless service that connects [InvenTree](https://inventree.org) inventory with marketplace
providers, starting with Lectronz. InvenTree stays the inventory and order-management system;
marketplaces own checkout and listings. This is an independent project, not affiliated with or
endorsed by InvenTree, Lectronz, Tindie or Shopify.

> **Status: Phase 0 (foundation).** Validated configuration and read-only connectivity checks
> only. The service performs **no writes** to InvenTree or any marketplace. Provider capabilities
> are not yet verified against a real account — see [docs/api/lectronz.md](docs/api/lectronz.md).

The governing specification is [AGENTS.md](AGENTS.md); decisions are recorded in
[docs/adr/](docs/adr/README.md).

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```sh
uv sync
cp config.example.toml marketplace.toml       # edit inventree.url and stores
export MARKETPLACE_INVENTREE_TOKEN=...          # least-privilege service account
export MARKETPLACE_LECTRONZ_MAIN_TOKEN=...
uv run marketplace config validate
uv run marketplace doctor            # or: doctor --json
uv run marketplace capabilities --provider lectronz
```

## Commands (Phase 0)

| Command | Effect |
|---|---|
| `marketplace doctor [--json]` | Checks config, InvenTree version/auth/roles and each store's read access. Read-only. |
| `marketplace listings list [--provider P] [--store ID] [--json]` | Lists listings of enabled stores (all pages, bounded). Read-only; prices are exact decimals (strings in JSON). |
| `marketplace config validate` | Validates the file and checks credentials are present (not printed). |
| `marketplace config show` | Prints the effective configuration as JSON, without credentials. |
| `marketplace capabilities [--provider P] [--json]` | Shows the recorded provider capability matrix and its evidence. |
| `marketplace version` | Prints the version. |

JSON goes to stdout; logs, warnings and errors go to stderr. Output is always UTF-8.

Exit codes: `0` success (warnings possible) · `1` internal error · `2` invalid configuration
or missing credentials · `3` failure · `4` partial success (some stores failed).

## Documentation
- [Configuration](docs/configuration.md)
- [InvenTree API contract](docs/api/inventree.md) · [Lectronz API contract](docs/api/lectronz.md)
- [Provider capability matrix](docs/capabilities.md)
- [Architecture decisions](docs/adr/README.md)
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## License
[MIT](LICENSE) ([ADR-0005](docs/adr/0005-license-and-project-name.md)).
