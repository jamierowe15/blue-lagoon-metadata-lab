# SPDX-License-Identifier: MIT
"""Read table structure and a small sample from PostgreSQL."""
import os

import psycopg
from psycopg import sql

from ..models import Column, Source, Table

COLUMNS_QUERY = """
    SELECT c.table_schema, c.table_name, c.column_name, c.data_type, c.is_nullable
    FROM information_schema.columns c
    JOIN information_schema.tables t USING (table_schema, table_name)
    WHERE t.table_type = 'BASE TABLE'
      AND c.table_schema NOT IN ('pg_catalog', 'information_schema')
    ORDER BY c.table_schema, c.table_name, c.ordinal_position
"""


def scan(source: Source, sample_rows: int) -> list[Table]:
    dsn = os.environ[source.settings["dsn_env"]]
    # Second safety layer. The first is a login that only has SELECT.
    with psycopg.connect(dsn, options="-c default_transaction_read_only=on") as db:
        grouped: dict[tuple[str, str], list] = {}
        for schema, table, column, data_type, nullable in db.execute(COLUMNS_QUERY):
            grouped.setdefault((schema, table), []).append(
                Column(column, data_type, nullable == "YES"))
        return [_table(db, schema, name, columns, sample_rows)
                for (schema, name), columns in grouped.items()]


def _table(db, schema: str, name: str, columns: list[Column], sample_rows: int) -> Table:
    target = sql.Identifier(schema, name)
    fields = sql.SQL(", ").join(sql.Identifier(c.name) for c in columns)
    rows = db.execute(
        sql.SQL("SELECT {} FROM {} LIMIT %s").format(fields, target), (sample_rows,)).fetchall()
    for i, column in enumerate(columns):
        column.samples = [str(row[i]) for row in rows if row[i] is not None]
    count = db.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(target)).fetchone()[0]
    return Table(name if schema == "public" else f"{schema}.{name}", count, columns)
