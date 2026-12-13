"""Small SQLite helpers for working with Chromium's profile databases."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

SIDECARS = ("-journal", "-wal", "-shm")


def sidecar(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def copy_db(src: Path, dst: Path) -> None:
    """Copy a database together with its journal files, so the copy is consistent."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    for s in SIDECARS:
        if sidecar(src, s).exists():
            shutil.copy2(sidecar(src, s), sidecar(dst, s))
        elif sidecar(dst, s).exists():
            sidecar(dst, s).unlink()


def connect(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), timeout=10)
    con.execute("PRAGMA foreign_keys=OFF")
    return con


def meta_version(path: Path) -> int | None:
    """The schema version Chromium recorded in the database's meta table."""
    if not path.exists():
        return None
    try:
        con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            row = con.execute("SELECT value FROM meta WHERE key='version'").fetchone()
        finally:
            con.close()
        return int(row[0]) if row else None
    except (sqlite3.Error, ValueError):
        return None


def has_table(con: sqlite3.Connection, table: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]


def common_columns(src: sqlite3.Connection, dst: sqlite3.Connection, table: str, drop=()) -> list[str]:
    dst_cols = set(columns(dst, table))
    return [c for c in columns(src, table) if c in dst_cols and c not in drop]


def insert(con: sqlite3.Connection, table: str, row: dict, verb: str = "INSERT OR IGNORE"):
    """Insert one row. Returns the new rowid, or None if the row was ignored."""
    cols = list(row)
    col_sql = ", ".join(f'"{c}"' for c in cols)
    sql = f'{verb} INTO "{table}" ({col_sql}) VALUES ({", ".join("?" for _ in cols)})'
    cur = con.execute(sql, [row[c] for c in cols])
    return cur.lastrowid if cur.rowcount == 1 else None


def rows(con: sqlite3.Connection, table: str, cols: list[str], where: str = "", params=()):
    col_sql = ", ".join(f'"{c}"' for c in cols)
    for r in con.execute(f'SELECT {col_sql} FROM "{table}" {where}', params):
        yield dict(zip(cols, r))


def merge_table(src, dst, table: str, drop=(), verb: str = "INSERT OR IGNORE", where: str = "",
                transform=None) -> int:
    """Copy rows of `table` from src to dst (columns both have). Returns rows added."""
    if not (has_table(src, table) and has_table(dst, table)):
        return 0
    cols = common_columns(src, dst, table, drop)
    added = 0
    for row in rows(src, table, cols, where):
        if transform:
            row = transform(row)
            if row is None:
                continue
        if insert(dst, table, row, verb) is not None:
            added += 1
    return added


def clear_sync_metadata(con: sqlite3.Connection) -> None:
    """Forget which sync account the data belonged to, so the new account adopts it."""
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        if "sync" in name and ("metadata" in name or "model_type_state" in name):
            con.execute(f'DELETE FROM "{name}"')
        elif name == "autofill_model_type_state":
            con.execute(f'DELETE FROM "{name}"')
