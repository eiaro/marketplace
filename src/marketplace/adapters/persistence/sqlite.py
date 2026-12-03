"""SQLite integration state (ADR-0008).

Schema changes are numbered migrations applied only by an explicit upgrade. The schema version
is PRAGMA user_version. Transactions are short and never span network calls.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from marketplace.domain.exposure import exceeds_exposure_limit
from marketplace.domain.listings import ExternalRef
from marketplace.domain.mapping import (
    DuplicateMappingError,
    ExposureLimitError,
    ListingMapping,
    MappingError,
    NewMapping,
)

MIGRATIONS: tuple[str, ...] = (
    # 1: listing mappings with append-only version history
    """
    CREATE TABLE listing_mapping (
        id INTEGER PRIMARY KEY,
        provider TEXT NOT NULL,
        account TEXT NOT NULL,
        resource TEXT NOT NULL,
        external_id TEXT NOT NULL,
        part_id INTEGER NOT NULL CHECK (part_id > 0),
        units_per_pack INTEGER NOT NULL CHECK (units_per_pack > 0),
        share_percent TEXT NOT NULL,
        active INTEGER NOT NULL CHECK (active IN (0, 1)),
        version INTEGER NOT NULL CHECK (version >= 1),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    ) STRICT;
    CREATE UNIQUE INDEX listing_mapping_active_listing
        ON listing_mapping (provider, account, resource, external_id) WHERE active = 1;
    CREATE INDEX listing_mapping_active_part ON listing_mapping (part_id) WHERE active = 1;
    CREATE TRIGGER listing_mapping_no_delete BEFORE DELETE ON listing_mapping
    BEGIN SELECT RAISE(ABORT, 'mappings are never deleted; deactivate instead'); END;

    CREATE TABLE listing_mapping_version (
        mapping_id INTEGER NOT NULL REFERENCES listing_mapping (id),
        version INTEGER NOT NULL,
        part_id INTEGER NOT NULL,
        units_per_pack INTEGER NOT NULL,
        share_percent TEXT NOT NULL,
        active INTEGER NOT NULL,
        change TEXT NOT NULL CHECK (change IN ('created', 'updated', 'deactivated')),
        changed_at TEXT NOT NULL,
        PRIMARY KEY (mapping_id, version)
    ) STRICT;
    CREATE TRIGGER listing_mapping_version_no_update BEFORE UPDATE ON listing_mapping_version
    BEGIN SELECT RAISE(ABORT, 'mapping history is append-only'); END;
    CREATE TRIGGER listing_mapping_version_no_delete BEFORE DELETE ON listing_mapping_version
    BEGIN SELECT RAISE(ABORT, 'mapping history is append-only'); END;
    """,
)
LATEST_SCHEMA_VERSION = len(MIGRATIONS)


class StorageError(Exception):
    """The state database is missing, unreadable or at an unexpected schema version."""


@dataclass(frozen=True)
class SchemaStatus:
    path: Path
    exists: bool
    version: int
    latest: int

    @property
    def current(self) -> bool:
        return self.exists and self.version == self.latest

    @property
    def too_new(self) -> bool:
        return self.version > self.latest


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, isolation_level=None, timeout=10)  # explicit transactions
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def schema_status(path: Path) -> SchemaStatus:
    """Inspect the database without creating or modifying it."""
    if not path.exists():
        return SchemaStatus(path, False, 0, LATEST_SCHEMA_VERSION)
    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:
        raise StorageError(f"cannot read state database {path}: {error}") from None
    return SchemaStatus(path, True, version, LATEST_SCHEMA_VERSION)


def upgrade(path: Path) -> tuple[int, int]:
    """Create or migrate the database to the latest schema. Returns (from, to)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = _connect(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        start = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if start > LATEST_SCHEMA_VERSION:
            raise StorageError(
                f"database schema {start} is newer than this program supports "
                f"({LATEST_SCHEMA_VERSION}); upgrade the program or restore a matching backup"
            )
        for number in range(start + 1, LATEST_SCHEMA_VERSION + 1):
            # executescript commits implicitly, so wrap each migration in its own transaction.
            conn.executescript(
                f"BEGIN IMMEDIATE;\n{MIGRATIONS[number - 1]}\nPRAGMA user_version = {number};\n"
                "COMMIT;"
            )
        return start, LATEST_SCHEMA_VERSION
    finally:
        conn.close()


def backup(source: Path, target: Path) -> None:
    """Consistent online copy using the SQLite backup API. Refuses to overwrite."""
    if target.exists():
        raise StorageError(f"backup target {target} already exists")
    if not source.exists():
        raise StorageError(f"state database {source} does not exist")
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def open_state(path: Path) -> sqlite3.Connection:
    """Open an existing database at the latest schema; never migrates implicitly."""
    status = schema_status(path)
    if not status.exists:
        raise StorageError(
            f"state database {path} does not exist; run 'marketplace db upgrade --apply'"
        )
    if status.too_new:
        raise StorageError(
            f"database schema {status.version} is newer than supported ({status.latest})"
        )
    if not status.current:
        raise StorageError(
            f"database schema {status.version} is outdated (latest {status.latest}); "
            "back it up, then run 'marketplace db upgrade --apply'"
        )
    return _connect(path)


def _iso(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


_COLUMNS = (
    "id, provider, account, resource, external_id, part_id, units_per_pack, share_percent, "
    "active, version, created_at, updated_at"
)


def _row_to_mapping(row: sqlite3.Row | tuple[object, ...]) -> ListingMapping:
    (
        mid,
        provider,
        account,
        resource,
        external_id,
        part_id,
        upp,
        share,
        active,
        version,
        created,
        updated,
    ) = tuple(row)
    return ListingMapping(
        mapping_id=int(str(mid)),
        listing=ExternalRef(str(provider), str(account), str(resource), str(external_id)),
        part_id=int(str(part_id)),
        units_per_pack=int(str(upp)),
        share_percent=Decimal(str(share)),
        active=bool(active),
        version=int(str(version)),
        created_at=datetime.fromisoformat(str(created)),
        updated_at=datetime.fromisoformat(str(updated)),
    )


class SqliteMappingRepository:
    def __init__(
        self, conn: sqlite3.Connection, *, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._conn = conn
        self._now = now

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        self._conn.execute("BEGIN IMMEDIATE")  # take the write lock before reading invariants
        try:
            yield self._conn
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    def _record_version(self, conn: sqlite3.Connection, m: ListingMapping, change: str) -> None:
        conn.execute(
            "INSERT INTO listing_mapping_version (mapping_id, version, part_id, units_per_pack, "
            "share_percent, active, change, changed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                m.mapping_id,
                m.version,
                m.part_id,
                m.units_per_pack,
                str(m.share_percent),
                int(m.active),
                change,
                _iso(m.updated_at),
            ),
        )

    def add(self, mapping: NewMapping, *, max_exposure_percent: Decimal) -> ListingMapping:
        ref = mapping.listing
        with self._transaction() as conn:
            existing = self._find_active(conn, ref)
            if existing is not None:
                raise DuplicateMappingError(
                    f"{ref} is already mapped to part {existing.part_id} "
                    f"(mapping {existing.mapping_id}); deactivate it first"
                )
            shares = [
                Decimal(str(row[0]))
                for row in conn.execute(
                    "SELECT share_percent FROM listing_mapping WHERE part_id = ? AND active = 1",
                    (mapping.part_id,),
                )
            ]
            if exceeds_exposure_limit([*shares, mapping.share_percent], max_exposure_percent):
                total = sum(shares, Decimal(0)) + mapping.share_percent
                raise ExposureLimitError(
                    f"part {mapping.part_id} would be exposed at {total}% "
                    f"(limit {max_exposure_percent}%); lower --share or the other mappings' "
                    "shares, or raise policy.exposure.max_percent deliberately"
                )
            stamp = self._now()
            cursor = conn.execute(
                "INSERT INTO listing_mapping (provider, account, resource, external_id, part_id, "
                "units_per_pack, share_percent, active, version, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)",
                (
                    ref.provider,
                    ref.account,
                    ref.resource,
                    ref.external_id,
                    mapping.part_id,
                    mapping.units_per_pack,
                    str(mapping.share_percent),
                    _iso(stamp),
                    _iso(stamp),
                ),
            )
            created = self._get(conn, int(cursor.lastrowid or 0))
            if created is None:
                raise StorageError("inserted mapping could not be read back")
            self._record_version(conn, created, "created")
        return created

    def deactivate(self, mapping_id: int) -> ListingMapping:
        with self._transaction() as conn:
            current = self._get(conn, mapping_id)
            if current is None:
                raise MappingError(f"mapping {mapping_id} does not exist")
            if not current.active:
                raise MappingError(f"mapping {mapping_id} is already inactive")
            conn.execute(
                "UPDATE listing_mapping SET active = 0, version = version + 1, updated_at = ? "
                "WHERE id = ?",
                (_iso(self._now()), mapping_id),
            )
            updated = self._get(conn, mapping_id)
            if updated is None:
                raise StorageError(f"mapping {mapping_id} disappeared during update")
            self._record_version(conn, updated, "deactivated")
        return updated

    def _get(self, conn: sqlite3.Connection, mapping_id: int) -> ListingMapping | None:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM listing_mapping WHERE id = ?",  # noqa: S608 - constant
            (mapping_id,),
        ).fetchone()
        return None if row is None else _row_to_mapping(row)

    def _find_active(self, conn: sqlite3.Connection, ref: ExternalRef) -> ListingMapping | None:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM listing_mapping WHERE provider = ? AND account = ? "  # noqa: S608
            "AND resource = ? AND external_id = ? AND active = 1",
            (ref.provider, ref.account, ref.resource, ref.external_id),
        ).fetchone()
        return None if row is None else _row_to_mapping(row)

    def get(self, mapping_id: int) -> ListingMapping | None:
        return self._get(self._conn, mapping_id)

    def find_active(self, listing: ExternalRef) -> ListingMapping | None:
        return self._find_active(self._conn, listing)

    def list_mappings(
        self, *, active_only: bool = True, part_id: int | None = None
    ) -> Sequence[ListingMapping]:
        query = f"SELECT {_COLUMNS} FROM listing_mapping WHERE 1 = 1"  # noqa: S608 - constant
        params: list[object] = []
        if active_only:
            query += " AND active = 1"
        if part_id is not None:
            query += " AND part_id = ?"
            params.append(part_id)
        query += " ORDER BY part_id, id"
        return [_row_to_mapping(row) for row in self._conn.execute(query, params)]

    def history(self, mapping_id: int) -> list[tuple[int, str, bool, str]]:
        """(version, change, active, changed_at) for audit and tests."""
        return [
            (int(r[0]), str(r[1]), bool(r[2]), str(r[3]))
            for r in self._conn.execute(
                "SELECT version, change, active, changed_at FROM listing_mapping_version "
                "WHERE mapping_id = ? ORDER BY version",
                (mapping_id,),
            )
        ]
