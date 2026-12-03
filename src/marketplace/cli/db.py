"""`marketplace db`: inspect, create/migrate and back up the local state database."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from marketplace.adapters.persistence.sqlite import (
    StorageError,
    backup,
    schema_status,
    upgrade,
)
from marketplace.cli.common import ApplyOption, ConfigOption, ExitCode, JsonOption, err, load

app = typer.Typer(help="Local state database (SQLite).", no_args_is_help=True)


@app.command("status")
def status(config_path: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show the database path and schema version. Read-only."""
    config = load(config_path)
    try:
        state = schema_status(config.storage.path)
    except StorageError as error:
        err(f"error: {error}")
        raise typer.Exit(ExitCode.FAILURE) from None
    payload = {
        "path": str(state.path),
        "exists": state.exists,
        "schema_version": state.version,
        "latest_schema_version": state.latest,
        "current": state.current,
    }
    if as_json:
        typer.echo(json.dumps(payload, indent=2))
    else:
        for key, value in payload.items():
            typer.echo(f"{key}: {value}")
    if state.too_new:
        raise typer.Exit(ExitCode.FAILURE)


@app.command("upgrade")
def upgrade_command(config_path: ConfigOption = None, apply: ApplyOption = False) -> None:
    """Create or migrate the database. Existing databases are backed up first."""
    config = load(config_path)
    path = config.storage.path
    try:
        state = schema_status(path)
    except StorageError as error:
        err(f"error: {error}")
        raise typer.Exit(ExitCode.FAILURE) from None
    if state.too_new:
        err(f"error: schema {state.version} is newer than supported ({state.latest})")
        raise typer.Exit(ExitCode.FAILURE)
    if state.current:
        typer.echo(f"{path}: schema {state.version} is current; nothing to do")
        return
    action = "create" if not state.exists else f"migrate schema {state.version} ->"
    typer.echo(f"plan: {action} {state.latest} at {path}")
    if not apply:
        typer.echo("preview only; re-run with --apply to perform it")
        return
    try:
        if state.exists:
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            target = path.with_name(f"{path.name}.pre-v{state.latest}-{stamp}.bak")
            backup(path, target)
            typer.echo(f"backup written to {target}")
        start, end = upgrade(path)
    except StorageError as error:
        err(f"error: {error}")
        raise typer.Exit(ExitCode.FAILURE) from None
    typer.echo(f"schema upgraded from {start} to {end}")


@app.command("backup")
def backup_command(
    to: Annotated[Path, typer.Option("--to", help="Target file (must not exist).")],
    config_path: ConfigOption = None,
) -> None:
    """Write a consistent copy of the database (safe while the service runs)."""
    config = load(config_path)
    try:
        backup(config.storage.path, to)
    except StorageError as error:
        err(f"error: {error}")
        raise typer.Exit(ExitCode.FAILURE) from None
    typer.echo(f"backup written to {to}")
