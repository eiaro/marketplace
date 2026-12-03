"""Shared CLI composition: configuration, adapters, state database and output helpers."""

from __future__ import annotations

import unicodedata
from contextlib import ExitStack
from enum import IntEnum
from pathlib import Path
from typing import Annotated

import typer

from marketplace.adapters.http import HttpOptions
from marketplace.adapters.inventree.client import InvenTreeClient
from marketplace.adapters.persistence.sqlite import (
    SqliteMappingRepository,
    StorageError,
    open_state,
)
from marketplace.adapters.providers.lectronz.client import LectronzReader
from marketplace.config.settings import (
    Config,
    ConfigError,
    StoreSettings,
    load_config,
    resolve_config_path,
    resolve_secret,
)
from marketplace.runtime.logging import configure_logging


class ExitCode(IntEnum):
    OK = 0
    INTERNAL = 1
    CONFIG = 2
    FAILURE = 3
    PARTIAL = 4


ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        "-c",
        help="Configuration file (default: $MARKETPLACE_CONFIG, then ./marketplace.toml).",
    ),
]
JsonOption = Annotated[bool, typer.Option("--json", help="Machine-readable JSON on stdout.")]
ApplyOption = Annotated[
    bool, typer.Option("--apply", help="Perform the change. Without it, only a preview is shown.")
]


def err(message: str) -> None:
    typer.echo(message, err=True)


def load(config_path: Path | None) -> Config:
    path = resolve_config_path(config_path)
    try:
        config = load_config(path)
    except ConfigError as error:
        err(f"error: {error}")
        raise typer.Exit(ExitCode.CONFIG) from None
    configure_logging(config.logging.level, config.logging.format)
    return config


def http_options(config: Config, ca_bundle: Path | None = None) -> HttpOptions:
    return HttpOptions(timeouts=config.http.timeouts, retry=config.http.retry, ca_bundle=ca_bundle)


def store_reader(config: Config, store: StoreSettings, stack: ExitStack) -> LectronzReader:
    """Build the read-only adapter for a store; its credential is resolved lazily."""
    token = resolve_secret(store.credential)
    reader = LectronzReader(
        store_id=store.id, token=token.get_secret_value(), options=http_options(config)
    )
    stack.callback(reader.close)
    return reader


def inventree_client(config: Config, stack: ExitStack) -> InvenTreeClient:
    token = resolve_secret(config.inventree.credential)
    client = InvenTreeClient(
        base_url=config.inventree.url,
        token=token.get_secret_value(),
        options=http_options(config, config.inventree.ca_bundle),
    )
    stack.callback(client.close)
    return client


def mapping_repository(config: Config, stack: ExitStack) -> SqliteMappingRepository:
    """Open the state database (never migrates implicitly); exit 2 if it is not ready."""
    try:
        conn = open_state(config.storage.path)
    except StorageError as error:
        err(f"error: {error}")
        raise typer.Exit(ExitCode.CONFIG) from None
    stack.callback(conn.close)
    return SqliteMappingRepository(conn)


def select_store(config: Config, provider: str | None, store: str | None) -> StoreSettings:
    """Exactly one enabled store matching the filters, or exit 2 with a hint."""
    matches = [
        s
        for s in config.stores
        if s.enabled
        and (provider is None or s.provider == provider)
        and (store is None or s.id == store)
    ]
    if len(matches) != 1:
        found = ", ".join(s.id for s in matches) or "none"
        err(
            f"error: need exactly one enabled store for this command (matches: {found}); "
            "use --store"
        )
        raise typer.Exit(ExitCode.CONFIG)
    return matches[0]


def terminal_safe(text: str | None, width: int | None = None) -> str:
    """Strip control/format characters from untrusted provider text before printing."""
    if text is None:
        return "-"
    cleaned = "".join(
        " " if unicodedata.category(ch).startswith(("C", "Z")) and ch != " " else ch for ch in text
    )
    if width is not None and len(cleaned) > width:
        cleaned = cleaned[: width - 1] + "…"
    return cleaned
