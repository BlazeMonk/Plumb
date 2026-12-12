"""Deterministic id minting (docs/06 §4 P1: "确定性可重放").

A replayable kernel cannot sprinkle ``uuid4()`` / randomness through its records — two runs of
the same scenario must produce byte-identical ids so an integration test can assert on them and a
resume can match them. So ids are monotonic counters scoped by prefix, seeded from whatever is
already persisted. This is the whole reason the module exists; it is a test base, not a toy.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from threading import Lock, local
import weakref


def _path_identity(path: Path) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
        return (st.st_dev, st.st_ino)
    except OSError:
        return None


def _is_sqlite_busy(error: sqlite3.OperationalError) -> bool:
    code = getattr(error, 'sqlite_errorcode', None)
    busy = code is not None and code & 0xff == sqlite3.SQLITE_BUSY
    msg = str(error).lower()
    return busy or 'locked' in msg or 'busy' in msg


def _safe_close(conn: sqlite3.Connection) -> None:
    try:
        if conn.in_transaction:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
        conn.close()
    except sqlite3.Error:
        pass


class _IdPoolEntry:
    __slots__ = ('conn', 'inode', 'in_use', 'closed', 'close_after_use', '_lock', '_finalizer', '__weakref__')

    def __init__(self, conn: sqlite3.Connection, inode: tuple[int, int] | None):
        self.conn = conn
        self.inode = inode
        self.in_use = False
        self.closed = False
        self.close_after_use = False
        self._lock = Lock()
        self._finalizer = weakref.finalize(self, _safe_close, conn)

    def close(self) -> None:
        with self._lock:
            if self.closed:
                return
            if self.in_use:
                self.close_after_use = True
                return
            self.closed = True
        self._finalizer()


class _IdPool:
    def __init__(self, path: Path):
        self._path = Path(path).resolve()
        self._local = local()
        self._entries_lock = Lock()
        self._entries: weakref.WeakSet[_IdPoolEntry] = weakref.WeakSet()
        self._closed = False

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            conn.execute('PRAGMA busy_timeout=30000')
            conn.execute('PRAGMA synchronous=NORMAL')
            try:
                mode_row = conn.execute('PRAGMA journal_mode').fetchone()
                if not mode_row or str(mode_row[0]).lower() != 'wal':
                    conn.execute('PRAGMA journal_mode=WAL')
            except sqlite3.OperationalError as error:
                if not _is_sqlite_busy(error):
                    raise
        except BaseException:
            _safe_close(conn)
            raise
        return conn

    def acquire(self) -> tuple[_IdPoolEntry | None, sqlite3.Connection]:
        current_inode = _path_identity(self._path)
        entry = getattr(self._local, 'entry', None)
        if entry is not None:
            need_close = False
            with entry._lock:
                stale = (
                    entry.closed
                    or entry.close_after_use
                    or (current_inode is not None and entry.inode is not None and entry.inode != current_inode)
                )
                if stale:
                    self._local.entry = None
                    if not entry.closed and not entry.in_use:
                        entry.closed = True
                        need_close = True
                    else:
                        entry.close_after_use = True
                    old_entry = entry
                    entry = None
                elif entry.in_use:
                    return None, self._open()
                else:
                    entry.in_use = True
                    if entry.inode is None and current_inode is not None:
                        entry.inode = current_inode
                    old_entry = None
            if old_entry is not None and need_close:
                old_entry._finalizer()

        if entry is None:
            conn = self._open()
            inode = _path_identity(self._path)
            if self._closed:
                return None, conn
            entry = _IdPoolEntry(conn, inode)
            entry.in_use = True
            with self._entries_lock:
                if self._closed:
                    entry.in_use = False
                    entry.close()
                    return None, self._open()
                self._entries.add(entry)
            self._local.entry = entry
        return entry, entry.conn

    def release(self, entry: _IdPoolEntry | None, *, broken: bool = False) -> None:
        if entry is None:
            return
        if not broken and entry.conn.in_transaction:
            try:
                entry.conn.rollback()
            except sqlite3.Error:
                broken = True
        need_close = False
        with entry._lock:
            entry.in_use = False
            if broken or entry.close_after_use or entry.closed or self._closed:
                if not entry.closed:
                    entry.closed = True
                    need_close = True
        if need_close:
            if getattr(self._local, 'entry', None) is entry:
                self._local.entry = None
            entry._finalizer()

    def close_all(self) -> None:
        self._closed = True
        with self._entries_lock:
            entries = list(self._entries)
        for entry in entries:
            entry.close()


@dataclass(slots=True, weakref_slot=True)
class IdSequencer:
    """Per-prefix monotonic counter. ``mint('wo')`` → ``wo-1``, ``wo-2``, …

    ``seed`` lets a kernel booting on an existing store continue past the highest id it already
    wrote, so ids stay unique across restarts without reading a global clock.
    """

    _counters: dict[str, int] = field(default_factory=dict)
    path: Path | None = None
    _lock: object = field(default_factory=Lock, repr=False, compare=False)
    _pool: object = field(default=None, init=False, repr=False, compare=False)
    _finalizer: object = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        if isinstance(self._counters, (str, Path)) and self.path is None:
            self.path = Path(self._counters)
            self._counters = {}
        if self.path is not None:
            self.path = Path(self.path)
            pool = _IdPool(self.path)
            self._pool = pool
            self._finalizer = weakref.finalize(self, pool.close_all)
            with self._database() as db:
                db.execute('CREATE TABLE IF NOT EXISTS counters (prefix TEXT PRIMARY KEY, value INTEGER)')

    def close(self) -> None:
        """Close all pooled SQLite connections held by this sequencer."""
        if self._pool is not None:
            self._pool.close_all()

    @contextmanager
    def _database(self):
        with self._lock:
            entry, db = self._pool.acquire()
            broken = False
            try:
                db.execute('BEGIN IMMEDIATE')
                try:
                    yield db
                    db.execute('COMMIT')
                except BaseException:
                    if db.in_transaction:
                        db.execute('ROLLBACK')
                    raise
            except sqlite3.DatabaseError:
                broken = True
                raise
            finally:
                if entry is None:
                    _safe_close(db)
                else:
                    self._pool.release(entry, broken=broken)

    def seed(self, prefix: str, highest: int) -> None:
        if self.path is not None:
            with self._database() as db:
                db.execute('INSERT INTO counters VALUES (?, ?) ON CONFLICT(prefix) DO UPDATE '
                           'SET value=MAX(value, excluded.value)', (prefix, highest))
            return
        with self._lock:
            self._counters[prefix] = max(self._counters.get(prefix, 0), highest)

    def seed_many(self, max_by_prefix: Mapping[str, int]) -> None:
        """Seed multiple prefix high-water marks in one single transaction."""
        items = [(prefix, int(highest)) for prefix, highest in max_by_prefix.items()
                 if isinstance(prefix, str) and prefix and int(highest) > 0]
        if not items:
            return
        if self.path is not None:
            with self._database() as db:
                db.executemany(
                    'INSERT INTO counters VALUES (?, ?) ON CONFLICT(prefix) DO UPDATE '
                    'SET value=MAX(value, excluded.value)',
                    items,
                )
            return
        with self._lock:
            for prefix, highest in items:
                self._counters[prefix] = max(self._counters.get(prefix, 0), highest)

    def mint(self, prefix: str) -> str:
        if self.path is not None:
            # A separate sequence database permits minting inside a task transaction. Reserved
            # numbers are never refunded on rollback, so concurrent coordinators cannot collide.
            with self._database() as db:
                row = db.execute('SELECT value FROM counters WHERE prefix=?', (prefix,)).fetchone()
                nxt = (row[0] if row else 0) + 1
                db.execute('INSERT INTO counters VALUES (?, ?) ON CONFLICT(prefix) DO UPDATE '
                           'SET value=excluded.value', (prefix, nxt))
            return f'{prefix}-{nxt}'
        with self._lock:
            nxt = self._counters.get(prefix, 0) + 1
            self._counters[prefix] = nxt
        return f'{prefix}-{nxt}'
