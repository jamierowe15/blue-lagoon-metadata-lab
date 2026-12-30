# SPDX-License-Identifier: MIT
"""Work out which columns feed which, by reading the pipeline SQL.

Each pipeline is one CREATE TABLE ... AS SELECT. Table names are written as
"source-name"."table", so lineage can cross from one system to another.
"""
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.lineage import lineage

DIALECT = "postgres"


def quoted(name: str) -> str:
    """Quoted names keep their capital letters. PostgreSQL lowercases the rest."""
    return '"' + name.replace('"', '""') + '"'


def edges(sql: str, catalogs: dict[str, dict]) -> list[dict]:
    statement = sqlglot.parse_one(sql, dialect=DIALECT)
    if not isinstance(statement, exp.Create) or not isinstance(statement.expression, exp.Query):
        raise ValueError("a pipeline must be CREATE TABLE ... AS SELECT")
    target = statement.this
    query = statement.expression
    known = {quoted(source): {quoted(t["name"]): {quoted(c["name"]): c["data_type"] for c in t["columns"]}
                              for t in catalog["tables"]}
             for source, catalog in catalogs.items()}

    found = set()
    for output in query.named_selects:
        root = lineage(exp.column(output, quoted=True), query, schema=known, dialect=DIALECT)
        for node in root.walk():
            # A node that ends at a real table is where the data came from.
            if isinstance(node.expression, exp.Table) and node.expression.db:
                column = exp.to_column(node.name, dialect=DIALECT).name
                origin = f"{node.expression.db}.{node.expression.name}.{column}"
                found.add((origin, f"{target.db}.{target.name}.{output}"))
    return [{"from": a, "to": b} for a, b in sorted(found)]


def from_folder(folder: Path, catalogs: dict[str, dict]) -> dict[str, list[dict]]:
    return {p.stem: edges(p.read_text(encoding="utf-8"), catalogs) for p in sorted(folder.glob("*.sql"))}
