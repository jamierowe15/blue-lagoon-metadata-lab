# SPDX-License-Identifier: MIT
"""Read table structure and a small sample from a SQLite file."""
import sqlite3
from contextlib import closing
from pathlib import Path

from ..models import Column, Source, Table


def quote(name: str) -> str:
    """Table names cannot be query parameters, so quote them safely."""
    return '"' + name.replace('"', '""') + '"'


def scan(source: Source, sample_rows: int) -> list[Table]:
    path = Path(source.settings["location"])
    if not path.exists():
        raise FileNotFoundError(f"{source.name}: no database at {path}")
    # mode=ro: the scanner cannot change the source, even by mistake.
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        names = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return [_table(db, name, sample_rows) for name in names]


def _table(db: sqlite3.Connection, name: str, sample_rows: int) -> Table:
    info = db.execute(f"PRAGMA table_info({quote(name)})").fetchall()
    rows = db.execute(f"SELECT * FROM {quote(name)} LIMIT ?", (sample_rows,)).fetchall()  # noqa: S608
    count = db.execute(f"SELECT COUNT(*) FROM {quote(name)}").fetchone()[0]  # noqa: S608
    columns = [
        Column(name=col[1], data_type=col[2].lower() or "unknown", nullable=not col[3],
               samples=[str(row[i]) for row in rows if row[i] is not None])
        for i, col in enumerate(info)
    ]
    return Table(name, count, columns)
