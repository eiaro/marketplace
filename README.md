# InvenTree marketplace integration (working name: `marketplace`)

A headless service that connects [InvenTree](https://inventree.org) inventory with marketplace
providers, starting with Lectronz. InvenTree stays the inventory and order-management system;
marketplaces own checkout and listings. This is an independent project, not affiliated with or
endorsed by InvenTree, Lectronz, Tindie or Shopify.

> **Status: early Phase 1.** Read-only diagnostics and listings, plus a local state database
> with explicit part ↔ listing mappings. The service performs **no writes** to InvenTree or any
> marketplace; mapping commands write only the local database. Provider capabilities and their
> evidence: [docs/capabilities.md](docs/capabilities.md).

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
uv run marketplace db upgrade --apply             # create the local state database
uv run marketplace doctor                         # or: doctor --json
uv run marketplace listings list --unmapped
uv run marketplace mapping add --part-id 123 --listing-id 456 --units-per-pack 5   # preview
uv run marketplace mapping add --part-id 123 --listing-id 456 --units-per-pack 5 --apply
```

## Commands

| Command | Effect |
|---|---|
| `marketplace doctor [--json]` | Checks config, InvenTree version/auth/roles and each store's read access. Read-only. |
| `marketplace listings list [--provider P] [--store ID] [--unmapped] [--json]` | Lists listings of enabled stores (all pages, bounded). Read-only; prices are exact decimals (strings in JSON). `--unmapped` needs the state database. |
| `marketplace mapping add --part-id N --listing-id L --units-per-pack U [--choice-id C] [--share P] [--store S] [--apply]` | Previews, or with `--apply` saves, a mapping. Checks the InvenTree part (active, salable, not virtual), the listing/choice, duplicates and the exposure limit; shows the derived unit price. |
| `marketplace mapping list [--part-id N] [--all] [--json]` | Lists mappings from the local database. |
| `marketplace mapping deactivate --id N [--apply]` | Deactivates a mapping; history is kept, nothing is deleted. |
| `marketplace db status [--json]` · `db upgrade [--apply]` · `db backup --to FILE` | Inspect, create/migrate (existing databases are backed up first) and back up the state database. |
| `marketplace config validate` | Validates the file and checks credentials are present (not printed). |
| `marketplace config show` | Prints the effective configuration as JSON, without credentials. |
| `marketplace capabilities [--provider P] [--json]` | Shows the recorded provider capability matrix and its evidence. |
| `marketplace version` | Prints the version. |

JSON goes to stdout; logs, warnings and errors go to stderr. Output is always UTF-8.

Commands that change anything preview by default and require `--apply`.

Exit codes: `0` success (warnings possible) · `1` internal error · `2` invalid configuration,
missing credentials or state database not ready · `3` failure, validation problem or conflict ·
`4` partial success (some stores failed).

## Documentation
- [Configuration](docs/configuration.md)
- [InvenTree API contract](docs/api/inventree.md) · [Lectronz API contract](docs/api/lectronz.md)
- [Provider capability matrix](docs/capabilities.md)
- [Architecture decisions](docs/adr/README.md)
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## License
[MIT](LICENSE) ([ADR-0005](docs/adr/0005-license-and-project-name.md)).
