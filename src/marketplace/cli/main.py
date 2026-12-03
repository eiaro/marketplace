"""Command-line entry point. Thin: composition and formatting only (AGENTS.md section 10).

Exit codes (stable once released):
  0  success (doctor may still report warnings)
  1  unexpected internal error
  2  invalid configuration or usage
  3  check/sync failure or conflict
  4  partial success (some stores failed, others succeeded)
"""

from __future__ import annotations

import json
import sys
from contextlib import ExitStack
from dataclasses import asdict, replace
from functools import partial
from typing import Annotated

import typer

from marketplace import __version__
from marketplace.adapters.persistence.sqlite import schema_status
from marketplace.adapters.providers.lectronz.capabilities import LECTRONZ_V1
from marketplace.application.doctor import CheckStatus, DoctorReport, StoreProbe, run_doctor
from marketplace.application.listings import ListingsReport, StoreSource, collect_listings
from marketplace.application.mappings import unmapped
from marketplace.application.ports import InvenTreeReader, ProviderReader
from marketplace.cli import db as db_commands
from marketplace.cli import mapping as mapping_commands
from marketplace.cli.common import (
    ConfigOption,
    ExitCode,
    JsonOption,
    inventree_client,
    mapping_repository,
    store_reader,
)
from marketplace.cli.common import err as _err
from marketplace.cli.common import load as _load
from marketplace.cli.common import terminal_safe as _terminal_safe
from marketplace.config.settings import ConfigError, StoreSettings, resolve_secret
from marketplace.domain.capabilities import CapabilityMatrix

__all__ = ["ExitCode", "app", "main"]


PROVIDER_CAPABILITIES: dict[str, CapabilityMatrix] = {"lectronz": LECTRONZ_V1}

app = typer.Typer(
    help="Headless marketplace integration for InvenTree (read-only towards external systems).",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect and validate configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")
listings_app = typer.Typer(help="Inspect marketplace listings (read-only).", no_args_is_help=True)
app.add_typer(listings_app, name="listings")
app.add_typer(db_commands.app, name="db")
app.add_typer(mapping_commands.app, name="mapping")


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


@app.command()
def doctor(config_path: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Check configuration, credentials and read-only API access. Never writes."""
    config = _load(config_path)

    with ExitStack() as stack:

        def inventree_factory() -> InvenTreeReader:
            return inventree_client(config, stack)

        def store_factory(store: StoreSettings) -> ProviderReader:
            return store_reader(config, store, stack)

        probes = [
            StoreProbe(store.id, store.enabled, partial(store_factory, store))
            for store in config.stores
        ]
        report = run_doctor(
            config, inventree_factory, probes, storage=partial(schema_status, config.storage.path)
        )

    _print_report(report, as_json)
    if any(c.error_class == "configuration" for c in report.checks):
        raise typer.Exit(ExitCode.CONFIG)
    if report.status is CheckStatus.FAIL:
        raise typer.Exit(ExitCode.FAILURE)


def _print_report(report: DoctorReport, as_json: bool) -> None:
    if as_json:
        payload = {"status": report.status, "checks": [asdict(c) for c in report.checks]}
        typer.echo(json.dumps(payload, indent=2))
        return
    for check in report.checks:
        typer.echo(f"[{check.status.upper():4}] {check.name}: {check.summary}")
        if check.hint:
            typer.echo(f"       hint: {check.hint}")
    typer.echo(f"overall: {report.status}")


@listings_app.command("list")
def listings_list(
    config_path: ConfigOption = None,
    provider: Annotated[str | None, typer.Option(help="Only stores of this provider.")] = None,
    store: Annotated[str | None, typer.Option(help="Only this store id.")] = None,
    only_unmapped: Annotated[
        bool, typer.Option("--unmapped", help="Only listings without an active mapping.")
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """List listings of the enabled stores. Read-only; no InvenTree access is needed."""
    config = _load(config_path)
    selected = [
        s
        for s in config.stores
        if s.enabled
        and (provider is None or s.provider == provider)
        and (store is None or s.id == store)
    ]
    if not selected:
        _err("error: no enabled store matches the given --provider/--store")
        raise typer.Exit(ExitCode.CONFIG)

    with ExitStack() as stack:
        sources = [
            StoreSource(s.id, s.provider, partial(store_reader, config, s, stack)) for s in selected
        ]
        report = collect_listings(sources)
        if only_unmapped:
            mappings = mapping_repository(config, stack).list_mappings()
            report = ListingsReport(
                [replace(s, listings=tuple(unmapped(s.listings, mappings))) for s in report.stores]
            )

    _print_listings(report, as_json)
    for failed in report.failed:
        _err(f"error: store {failed.store_id}: {failed.error}")
    for result in report.stores:
        for warning in result.warnings:
            _err(f"warning: store {result.store_id}: {warning}")
    if any(s.error_class == "configuration" for s in report.failed):
        raise typer.Exit(ExitCode.CONFIG)
    if report.failed:
        raise typer.Exit(
            ExitCode.FAILURE if len(report.failed) == len(report.stores) else ExitCode.PARTIAL
        )


def _print_listings(report: ListingsReport, as_json: bool) -> None:
    if as_json:
        payload = {
            "stores": [
                {
                    "store_id": s.store_id,
                    "provider": s.provider,
                    "ok": s.ok,
                    "error": s.error,
                    "error_class": s.error_class,
                    "warnings": list(s.warnings),
                    "listings": [
                        {
                            "ref": str(listing.ref),
                            "external_id": listing.ref.external_id,
                            "title": listing.title,
                            "status": listing.status,
                            "sku": listing.sku,
                            # Decimal as string: exact, never a binary float.
                            "price": {
                                "amount": str(listing.price.amount),
                                "currency": listing.price.currency,
                            },
                            "stock_available": listing.stock_available,
                            "variants": [
                                {
                                    "ref": str(v.ref),
                                    "option": v.option_name,
                                    "choice": v.choice_name,
                                    "sku": v.sku,
                                    "stock_available": v.stock_available,
                                }
                                for v in listing.variants
                            ],
                        }
                        for listing in s.listings
                    ],
                }
                for s in report.stores
            ]
        }
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    header = (
        f"{'STORE':<16} {'ID':>8}  {'STATUS':<12} {'STOCK':>6} {'PRICE':>12}  {'SKU':<16} TITLE"
    )
    typer.echo(header)
    for s in report.stores:
        for listing in s.listings:
            price = f"{listing.price.amount} {listing.price.currency}"
            typer.echo(
                f"{_terminal_safe(s.store_id, 16):<16} {listing.ref.external_id:>8}  "
                f"{_terminal_safe(listing.status, 12):<12} {listing.stock_available:>6} "
                f"{price:>12}  {_terminal_safe(listing.sku, 16):<16} "
                f"{_terminal_safe(listing.title, 60)}"
            )
            for v in listing.variants:
                stock = "-" if v.stock_available is None else str(v.stock_available)
                typer.echo(
                    f"{'':<16} {'':>8}  {'  option':<12} {stock:>6} {'':>12}  "
                    f"{_terminal_safe(v.sku, 16):<16} "
                    f"{_terminal_safe(v.option_name, 30)}: {_terminal_safe(v.choice_name, 30)}"
                )
    total = sum(len(s.listings) for s in report.stores)
    typer.echo(f"{total} listing(s) from {len(report.stores) - len(report.failed)} store(s)")


@config_app.command("validate")
def config_validate(config_path: ConfigOption = None) -> None:
    """Validate the configuration file and check that credentials are present (not used)."""
    config = _load(config_path)
    sources = [("inventree", config.inventree.credential)]
    sources += [(f"store.{s.id}", s.credential) for s in config.stores if s.enabled]
    missing = False
    for name, source in sources:
        try:
            resolve_secret(source)
        except ConfigError as error:
            missing = True
            _err(f"error: {name}: {error}")
    if missing:
        raise typer.Exit(ExitCode.CONFIG)
    typer.echo("configuration is valid; all required credentials are present")


@config_app.command("show")
def config_show(config_path: ConfigOption = None) -> None:
    """Print the effective configuration as JSON (credentials are never included)."""
    config = _load(config_path)
    typer.echo(config.model_dump_json(indent=2))


@app.command()
def capabilities(
    provider: Annotated[str | None, typer.Option(help="Only this provider.")] = None,
    as_json: JsonOption = False,
) -> None:
    """Show the recorded provider capability matrix with evidence."""
    matrices = list(PROVIDER_CAPABILITIES.values())
    if provider is not None:
        if provider not in PROVIDER_CAPABILITIES:
            _err(f"error: unknown provider '{provider}'")
            raise typer.Exit(ExitCode.CONFIG)
        matrices = [PROVIDER_CAPABILITIES[provider]]
    if as_json:
        payload = [
            {
                "provider": m.provider,
                "api_version": m.api_version,
                "capabilities": [
                    {
                        "feature": c.feature,
                        "state": c.state,
                        "write": c.is_write,
                        "evidence": c.evidence,
                        "checked_on": c.checked_on.isoformat() if c.checked_on else None,
                        "notes": c.notes,
                    }
                    for c in m.capabilities
                ],
            }
            for m in matrices
        ]
        typer.echo(json.dumps(payload, indent=2))
        return
    for m in matrices:
        typer.echo(f"{m.provider} {m.api_version}")
        for c in m.capabilities:
            kind = "write" if c.is_write else "read "
            typer.echo(f"  {kind} {c.feature:<28} {c.state:<22} {c.evidence}")


def _ensure_utf8_output() -> None:
    """Always emit UTF-8, so provider text (e.g. "10 kΩ") cannot crash piped output.

    On Windows, redirected stdout otherwise uses the ANSI code page (e.g. cp1252).
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    _ensure_utf8_output()
    try:
        app()
    except KeyboardInterrupt:
        _err("interrupted")
        sys.exit(130)
