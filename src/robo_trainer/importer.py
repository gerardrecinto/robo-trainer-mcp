"""`robo-trainer-mcp import FILE`: restore a file written by `export` into the local database."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from .db import db_path, init_db

# A fresh database already holds this one default row, so it is replaced, not treated as existing data.
SINGLETONS = {"nutrition_goals"}

USAGE = "usage: robo-trainer-mcp import FILE"


def _fail(msg: str) -> int:
    print(f"robo-trainer-mcp: {msg}", file=sys.stderr)
    return 1


def load(path: Path) -> dict[str, list[dict]]:
    """Read an export file and check its shape. Raises ValueError with a plain message."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON ({exc.msg} at line {exc.lineno})") from exc
    tables = doc.get("tables") if isinstance(doc, dict) else None
    if not isinstance(tables, dict) or not all(
        isinstance(rows, list) and all(isinstance(r, dict) for r in rows) for rows in tables.values()
    ):
        raise ValueError(f"{path} is not a robo-trainer export (no \"tables\" object of row lists)")
    return tables


def restore(conn: sqlite3.Connection, tables: dict[str, list[dict]]) -> dict[str, int]:
    """Insert every row in one transaction. Table and column names must exist in the live schema."""
    live = {
        r[0]: {c[1] for c in conn.execute(f'PRAGMA table_info("{r[0]}")')}
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    }
    for name, rows in tables.items():
        if name not in live:
            raise ValueError(f"unknown table \"{name}\" (this version has: {', '.join(sorted(live))})")
        for row in rows:
            extra = set(row) - live[name]
            if extra:
                raise ValueError(f"table \"{name}\" has unknown column(s): {', '.join(sorted(extra))}")
    for name, rows in tables.items():
        if rows and name not in SINGLETONS and conn.execute(f'SELECT 1 FROM "{name}" LIMIT 1').fetchone():
            raise ValueError(
                f"table \"{name}\" already has data. Import only fills empty tables, "
                "so point ROBO_TRAINER_HOME at an empty folder first."
            )
    counts: dict[str, int] = {}
    with conn:
        for name, rows in tables.items():
            for row in rows:
                cols = list(row)
                if not cols:
                    continue
                verb = "INSERT OR REPLACE" if name in SINGLETONS else "INSERT"
                conn.execute(
                    f'{verb} INTO "{name}" ({", ".join(chr(34) + c + chr(34) for c in cols)}) '
                    f'VALUES ({", ".join("?" * len(cols))})',
                    [row[c] for c in cols],
                )
            counts[name] = len(rows)
    return counts


def main(args: list[str]) -> int:
    if len(args) != 1 or args[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    src = Path(args[0])
    try:
        tables = load(src)
    except ValueError as exc:
        return _fail(str(exc))
    dest = db_path()
    existed = dest.exists()
    init_db()
    conn = sqlite3.connect(dest)
    try:
        counts = restore(conn, tables)
    except (ValueError, sqlite3.Error) as exc:
        conn.close()
        if not existed:
            # Leave no empty database behind when a fresh import fails.
            dest.unlink(missing_ok=True)
        return _fail(f"import failed, nothing was changed: {exc}")
    conn.close()
    total = sum(counts.values())
    print(f"imported {total} rows into {len([c for c in counts.values() if c])} tables at {dest}")
    return 0
