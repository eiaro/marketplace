"""Integration tests against real SQLite files (ADR-0008)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from marketplace.adapters.persistence.sqlite import (
    LATEST_SCHEMA_VERSION,
    SqliteMappingRepository,
    StorageError,
    backup,
    open_state,
    schema_status,
    upgrade,
)
from marketplace.domain.listings import ExternalRef
from marketplace.domain.mapping import DuplicateMappingError, ExposureLimitError, NewMapping

D = Decimal
LIMIT = D(100)


def ref(external_id: str, resource: str = "product", store: str = "main") -> ExternalRef:
    return ExternalRef("lectronz", store, resource, external_id)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "state.db"
    upgrade(path)
    return path


@pytest.fixture
def repo(db: Path) -> SqliteMappingRepository:
    return SqliteMappingRepository(open_state(db))


def test_status_never_creates_the_database(tmp_path: Path) -> None:
    path = tmp_path / "missing.db"
    status = schema_status(path)
    assert (status.exists, status.version, status.current) == (False, 0, False)
    assert not path.exists()


def test_upgrade_creates_then_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "state.db"
    assert upgrade(path) == (0, LATEST_SCHEMA_VERSION)
    assert upgrade(path) == (LATEST_SCHEMA_VERSION, LATEST_SCHEMA_VERSION)
    assert schema_status(path).current


def test_open_state_refuses_missing_outdated_and_newer(tmp_path: Path) -> None:
    with pytest.raises(StorageError, match="db upgrade"):
        open_state(tmp_path / "missing.db")
    outdated = tmp_path / "outdated.db"
    sqlite3.connect(outdated).close()  # version 0, exists
    with pytest.raises(StorageError, match="outdated"):
        open_state(outdated)
    newer = tmp_path / "newer.db"
    conn = sqlite3.connect(newer)
    conn.execute(f"PRAGMA user_version = {LATEST_SCHEMA_VERSION + 1}")
    conn.close()
    with pytest.raises(StorageError, match="newer"):
        open_state(newer)
    with pytest.raises(StorageError, match="newer"):
        upgrade(newer)


def test_add_list_deactivate_with_history(repo: SqliteMappingRepository) -> None:
    created = repo.add(NewMapping(ref("1"), 123, 5, D(60)), max_exposure_percent=LIMIT)
    assert (created.version, created.active, created.share_percent) == (1, True, D(60))
    assert created.created_at.tzinfo is not None
    assert repo.find_active(ref("1")) == created
    assert repo.list_mappings(part_id=123) == [created]

    deactivated = repo.deactivate(created.mapping_id)
    assert (deactivated.active, deactivated.version) == (False, 2)
    assert repo.list_mappings() == []
    assert repo.list_mappings(active_only=False) == [deactivated]
    assert [(v, c, a) for v, c, a, _ in repo.history(created.mapping_id)] == [
        (1, "created", True),
        (2, "deactivated", False),
    ]
    # A deactivated listing can be mapped again; history of the old mapping is kept.
    again = repo.add(NewMapping(ref("1"), 456, 1, D(100)), max_exposure_percent=LIMIT)
    assert again.mapping_id != created.mapping_id


def test_duplicate_active_mapping_is_rejected(repo: SqliteMappingRepository) -> None:
    repo.add(NewMapping(ref("1"), 123, 5, D(10)), max_exposure_percent=LIMIT)
    with pytest.raises(DuplicateMappingError, match="already mapped"):
        repo.add(NewMapping(ref("1"), 999, 1, D(10)), max_exposure_percent=LIMIT)
    # Same external id in another store is a different listing.
    repo.add(NewMapping(ref("1", store="other"), 123, 5, D(10)), max_exposure_percent=LIMIT)


def test_exposure_limit_is_enforced_per_part(repo: SqliteMappingRepository) -> None:
    repo.add(NewMapping(ref("1"), 123, 1, D(60)), max_exposure_percent=LIMIT)
    with pytest.raises(ExposureLimitError, match=r"exposed at 100\.01%"):
        repo.add(NewMapping(ref("2"), 123, 5, D("40.01")), max_exposure_percent=LIMIT)
    repo.add(NewMapping(ref("2"), 123, 5, D(40)), max_exposure_percent=LIMIT)
    # Other parts are independent pools.
    repo.add(NewMapping(ref("3"), 124, 1, D(100)), max_exposure_percent=LIMIT)
    # Deliberate over-commit is possible only with a raised limit.
    repo.add(NewMapping(ref("4"), 123, 10, D(50)), max_exposure_percent=D(150))
    assert sum(m.share_percent for m in repo.list_mappings(part_id=123)) == D(150)


def test_failed_add_leaves_no_trace(repo: SqliteMappingRepository) -> None:
    repo.add(NewMapping(ref("1"), 123, 1, D(100)), max_exposure_percent=LIMIT)
    with pytest.raises(ExposureLimitError):
        repo.add(NewMapping(ref("2"), 123, 1, D(1)), max_exposure_percent=LIMIT)
    assert len(repo.list_mappings(active_only=False)) == 1
    assert repo.find_active(ref("2")) is None


def test_two_connections_cannot_jointly_exceed_the_limit(db: Path) -> None:
    first = SqliteMappingRepository(open_state(db))
    second = SqliteMappingRepository(open_state(db))
    first.add(NewMapping(ref("1"), 123, 1, D(60)), max_exposure_percent=LIMIT)
    with pytest.raises(ExposureLimitError):
        second.add(NewMapping(ref("2"), 123, 1, D(60)), max_exposure_percent=LIMIT)


def test_mappings_and_history_cannot_be_deleted_or_rewritten(
    db: Path, repo: SqliteMappingRepository
) -> None:
    created = repo.add(NewMapping(ref("1"), 123, 5, D(100)), max_exposure_percent=LIMIT)
    conn = sqlite3.connect(db)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
            conn.execute("DELETE FROM listing_mapping WHERE id = ?", (created.mapping_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE listing_mapping_version SET part_id = 1")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM listing_mapping_version")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            conn.execute(
                "INSERT INTO listing_mapping (provider, account, resource, external_id, part_id, "
                "units_per_pack, share_percent, active, version, created_at, updated_at) "
                "VALUES ('p', 'a', 'product', 'x', 1, 0, '1', 1, 1, 't', 't')"
            )
    finally:
        conn.close()


def test_deactivate_errors(repo: SqliteMappingRepository) -> None:
    from marketplace.domain.mapping import MappingError

    with pytest.raises(MappingError, match="does not exist"):
        repo.deactivate(99)
    created = repo.add(NewMapping(ref("1"), 123, 5, D(100)), max_exposure_percent=LIMIT)
    repo.deactivate(created.mapping_id)
    with pytest.raises(MappingError, match="already inactive"):
        repo.deactivate(created.mapping_id)


def test_timestamps_are_utc(db: Path) -> None:
    fixed = datetime(2026, 12, 3, 13, 0, tzinfo=UTC)
    repo = SqliteMappingRepository(open_state(db), now=lambda: fixed)
    created = repo.add(NewMapping(ref("1"), 123, 5, D(100)), max_exposure_percent=LIMIT)
    assert created.created_at == fixed
    assert created.created_at.utcoffset().total_seconds() == 0  # type: ignore[union-attr]


def test_backup_is_consistent_and_never_overwrites(
    tmp_path: Path, db: Path, repo: SqliteMappingRepository
) -> None:
    repo.add(NewMapping(ref("1"), 123, 5, D(100)), max_exposure_percent=LIMIT)
    target = tmp_path / "backup.db"
    backup(db, target)
    restored = SqliteMappingRepository(open_state(target))
    assert [m.listing for m in restored.list_mappings()] == [ref("1")]
    with pytest.raises(StorageError, match="already exists"):
        backup(db, target)
    with pytest.raises(StorageError, match="does not exist"):
        backup(tmp_path / "nope.db", tmp_path / "x.db")
