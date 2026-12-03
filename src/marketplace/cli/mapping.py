"""`marketplace mapping`: explicit part <-> listing mappings (local state only)."""

from __future__ import annotations

import json
from contextlib import ExitStack
from decimal import Decimal, InvalidOperation
from typing import Annotated

import typer

from marketplace.application.mappings import (
    AddMappingPlan,
    AddMappingRequest,
    apply_add_mapping,
    plan_add_mapping,
)
from marketplace.cli.common import (
    ApplyOption,
    ConfigOption,
    ExitCode,
    JsonOption,
    err,
    inventree_client,
    load,
    mapping_repository,
    select_store,
    store_reader,
    terminal_safe,
)
from marketplace.config.settings import ConfigError
from marketplace.domain.errors import IntegrationError
from marketplace.domain.mapping import ListingMapping, MappingError

app = typer.Typer(
    help="Map InvenTree parts to marketplace listings (writes only the local database).",
    no_args_is_help=True,
)


def _decimal(value: str, name: str) -> Decimal:
    try:
        result = Decimal(value)
    except InvalidOperation:
        err(f"error: {name} must be a decimal number")
        raise typer.Exit(ExitCode.CONFIG) from None
    if not result.is_finite():
        err(f"error: {name} must be finite")
        raise typer.Exit(ExitCode.CONFIG)
    return result


def _mapping_dict(m: ListingMapping) -> dict[str, object]:
    return {
        "id": m.mapping_id,
        "listing": str(m.listing),
        "part_id": m.part_id,
        "units_per_pack": m.units_per_pack,
        "share_percent": str(m.share_percent),
        "active": m.active,
        "version": m.version,
        "created_at": m.created_at.isoformat(),
        "updated_at": m.updated_at.isoformat(),
    }


def _print_plan(plan: AddMappingPlan) -> None:
    typer.echo(f"listing:  {plan.target}")
    if plan.listing is not None:
        typer.echo(
            f"          {terminal_safe(plan.listing.title, 70)} "
            f"[{terminal_safe(plan.listing.status)}] "
            f"{plan.listing.price.amount} {plan.listing.price.currency}"
        )
    if plan.part is not None:
        ipn = f" (IPN {terminal_safe(plan.part.ipn)})" if plan.part.ipn else ""
        typer.echo(f"part:     {plan.part.pk} {terminal_safe(plan.part.full_name, 70)}{ipn}")
    r = plan.request
    typer.echo(f"pack:     {r.units_per_pack} unit(s) per pack, share {r.share_percent}%")
    if plan.unit_price is not None:
        u = plan.unit_price
        typer.echo(
            f"price:    {u.unit_price.amount} {u.unit_price.currency} per unit "
            f"(remainder {u.remainder.amount} per pack)"
        )
    others = ", ".join(f"#{m.mapping_id} {m.share_percent}%" for m in plan.existing_for_part)
    typer.echo(
        f"exposure: part total {plan.resulting_share_percent}% of stock "
        f"(limit {plan.max_exposure_percent}%)" + (f"; existing: {others}" if others else "")
    )
    for warning in plan.warnings:
        typer.echo(f"warning:  {warning}")
    for problem in plan.problems:
        typer.echo(f"problem:  {problem}")


@app.command("add")
def add(
    part_id: Annotated[int, typer.Option("--part-id", help="InvenTree part pk.")],
    listing_id: Annotated[str, typer.Option("--listing-id", help="Provider listing id.")],
    units_per_pack: Annotated[
        int, typer.Option("--units-per-pack", help="Physical units in one sold pack.")
    ],
    choice_id: Annotated[
        str | None, typer.Option("--choice-id", help="Option choice id, to map one variant.")
    ] = None,
    share: Annotated[
        str, typer.Option("--share", help="Percent of the part's stock this listing may expose.")
    ] = "100",
    provider: Annotated[str | None, typer.Option(help="Provider of the store.")] = None,
    store: Annotated[str | None, typer.Option(help="Store id (needed if several).")] = None,
    config_path: ConfigOption = None,
    apply: ApplyOption = False,
) -> None:
    """Preview (default) or --apply a new mapping. Reads InvenTree and the provider."""
    config = load(config_path)
    selected = select_store(config, provider, store)
    request = AddMappingRequest(
        store_id=selected.id,
        provider=selected.provider,
        listing_id=listing_id.strip(),
        choice_id=choice_id.strip() if choice_id else None,
        part_id=part_id,
        units_per_pack=units_per_pack,
        share_percent=_decimal(share, "--share"),
    )
    max_percent = config.policy.exposure.max_percent
    with ExitStack() as stack:
        repo = mapping_repository(config, stack)
        try:
            plan = plan_add_mapping(
                request,
                parts=inventree_client(config, stack),
                listings=store_reader(config, selected, stack),
                repo=repo,
                max_exposure_percent=max_percent,
            )
        except ConfigError as error:
            err(f"error: {error}")
            raise typer.Exit(ExitCode.CONFIG) from None
        except (IntegrationError, ValueError) as error:
            err(f"error: {error}")
            raise typer.Exit(ExitCode.FAILURE) from None
        _print_plan(plan)
        if not plan.ok:
            raise typer.Exit(ExitCode.FAILURE)
        if not apply:
            typer.echo("preview only; re-run with --apply to save this mapping")
            return
        try:
            created = apply_add_mapping(plan, repo)
        except MappingError as error:
            err(f"error: {error}")
            raise typer.Exit(ExitCode.FAILURE) from None
    typer.echo(f"saved mapping #{created.mapping_id} (version {created.version})")


@app.command("list")
def list_command(
    part_id: Annotated[int | None, typer.Option("--part-id", help="Only this part.")] = None,
    include_inactive: Annotated[
        bool, typer.Option("--all", help="Include deactivated mappings.")
    ] = False,
    config_path: ConfigOption = None,
    as_json: JsonOption = False,
) -> None:
    """List mappings from the local database. Read-only; no network access."""
    config = load(config_path)
    with ExitStack() as stack:
        mappings = mapping_repository(config, stack).list_mappings(
            active_only=not include_inactive, part_id=part_id
        )
    if as_json:
        typer.echo(json.dumps([_mapping_dict(m) for m in mappings], indent=2))
        return
    typer.echo(f"{'ID':>5} {'PART':>7} {'UNITS':>6} {'SHARE':>7} {'ACTIVE':<6} LISTING")
    for m in mappings:
        typer.echo(
            f"{m.mapping_id:>5} {m.part_id:>7} {m.units_per_pack:>6} "
            f"{str(m.share_percent) + '%':>7} {'yes' if m.active else 'no':<6} {m.listing}"
        )
    typer.echo(f"{len(mappings)} mapping(s)")


@app.command("deactivate")
def deactivate(
    mapping_id: Annotated[int, typer.Option("--id", help="Mapping id.")],
    config_path: ConfigOption = None,
    apply: ApplyOption = False,
) -> None:
    """Deactivate a mapping (history is kept; mappings are never deleted)."""
    config = load(config_path)
    with ExitStack() as stack:
        repo = mapping_repository(config, stack)
        current = repo.get(mapping_id)
        if current is None or not current.active:
            err(f"error: no active mapping with id {mapping_id}")
            raise typer.Exit(ExitCode.FAILURE)
        typer.echo(
            f"plan: deactivate #{current.mapping_id} {current.listing} -> part {current.part_id}"
        )
        if not apply:
            typer.echo("preview only; re-run with --apply to deactivate")
            return
        updated = repo.deactivate(mapping_id)
    typer.echo(f"deactivated mapping #{updated.mapping_id} (version {updated.version})")
