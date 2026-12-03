"""Command-line entry point. Thin: composition and formatting only (AGENTS.md section 10).

Exit codes (stable once released):
  0  success (doctor may still report warnings)
  1  unexpected internal error
  2  invalid configuration or usage
  3  check/sync failure or conflict
  4  partial success (reserved for sync commands)
"""

from __future__ import annotations

import json
import sys
from contextlib import ExitStack
from dataclasses import asdict
from enum import IntEnum
from functools import partial
from pathlib import Path
from typing import Annotated

import typer

from marketplace import __version__
from marketplace.adapters.http import HttpOptions
from marketplace.adapters.inventree.client import InvenTreeClient
from marketplace.adapters.providers.lectronz.capabilities import LECTRONZ_V1
from marketplace.adapters.providers.lectronz.client import LectronzReader
from marketplace.application.doctor import CheckStatus, DoctorReport, StoreProbe, run_doctor
from marketplace.application.ports import InvenTreeReader, ProviderReader
from marketplace.config.settings import (
    Config,
    ConfigError,
    StoreSettings,
    load_config,
    resolve_config_path,
    resolve_secret,
)
from marketplace.domain.capabilities import CapabilityMatrix
from marketplace.runtime.logging import configure_logging


class ExitCode(IntEnum):
    OK = 0
    INTERNAL = 1
    CONFIG = 2
    FAILURE = 3
    PARTIAL = 4


PROVIDER_CAPABILITIES: dict[str, CapabilityMatrix] = {"lectronz": LECTRONZ_V1}

app = typer.Typer(
    help="Headless marketplace integration for InvenTree (Phase 0: read-only).",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect and validate configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")

ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        "-c",
        help="Configuration file (default: $MARKETPLACE_CONFIG, then ./marketplace.toml).",
    ),
]
JsonOption = Annotated[bool, typer.Option("--json", help="Machine-readable JSON on stdout.")]


def _err(message: str) -> None:
    typer.echo(message, err=True)


def _load(config_path: Path | None) -> Config:
    path = resolve_config_path(config_path)
    try:
        config = load_config(path)
    except ConfigError as error:
        _err(f"error: {error}")
        raise typer.Exit(ExitCode.CONFIG) from None
    configure_logging(config.logging.level, config.logging.format)
    return config


def _http_options(config: Config, ca_bundle: Path | None = None) -> HttpOptions:
    return HttpOptions(timeouts=config.http.timeouts, retry=config.http.retry, ca_bundle=ca_bundle)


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
            token = resolve_secret(config.inventree.credential)
            client = InvenTreeClient(
                base_url=config.inventree.url,
                token=token.get_secret_value(),
                options=_http_options(config, config.inventree.ca_bundle),
            )
            stack.callback(client.close)
            return client

        def store_factory(store: StoreSettings) -> ProviderReader:
            token = resolve_secret(store.credential)
            reader = LectronzReader(
                store_id=store.id, token=token.get_secret_value(), options=_http_options(config)
            )
            stack.callback(reader.close)
            return reader

        probes = [
            StoreProbe(store.id, store.enabled, partial(store_factory, store))
            for store in config.stores
        ]
        report = run_doctor(config, inventree_factory, probes)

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


def main() -> None:
    try:
        app()
    except KeyboardInterrupt:
        _err("interrupted")
        sys.exit(130)
