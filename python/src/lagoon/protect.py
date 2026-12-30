# SPDX-License-Identifier: MIT
"""Turn what was found into protection: views that leave sensitive columns empty.

Analysts are given the views and never the tables. A column that lineage found
is covered as well, and so is one that still waits for a person to decide.
"""
from collections.abc import Iterable, Iterator

from .scan import columns

SCHEMA = "masked"


def covered(catalogs: dict[str, dict], hidden: Iterable[str]) -> dict[str, str]:
    """Every column to leave empty, with the reason."""
    hidden, reasons = set(hidden), {}
    for path, column in columns(catalogs):
        if path in hidden:
            reasons[path] = "built from sensitive data"
        elif column["status"] == "review":
            reasons[path] = "waiting for a decision"
        elif column["sensitivity"] != "Internal":
            reasons[path] = column["label"] or column["sensitivity"]
    return reasons


def quote(name: str) -> str:
    """Names come from scanned systems, so they are never placed in SQL as they are."""
    return '"' + name.replace('"', '""') + '"'


def script(source: str, catalog: dict, reasons: dict[str, str], role: str) -> str:
    """PostgreSQL statements that create one view per table and let one role read them."""
    return "\n".join(["BEGIN;", f"CREATE SCHEMA IF NOT EXISTS {quote(SCHEMA)};",
                      *_views(source, catalog, reasons, role),
                      f"GRANT USAGE ON SCHEMA {quote(SCHEMA)} TO {quote(role)};", "COMMIT;"]) + "\n"


def _views(source: str, catalog: dict, reasons: dict[str, str], role: str) -> Iterator[str]:
    for table in catalog["tables"]:
        # The scanner writes "schema.table" for every schema except public.
        schema, _, name = table["name"].rpartition(".")
        view = f"{quote(SCHEMA)}.{quote(table['name'])}"
        # Columns are listed one by one, so a column added later stays out until it is scanned.
        # The CASE keeps the column's type and is always empty.
        fields = [f"  CASE WHEN false THEN {c} END AS {c}" if f"{source}.{table['name']}.{column['name']}" in reasons
                  else f"  {c}" for column in table["columns"] if (c := quote(column["name"]))]
        yield f"\nDROP VIEW IF EXISTS {view};"
        yield (f"CREATE VIEW {view} WITH (security_barrier) AS SELECT\n" + ",\n".join(fields)
               + f"\nFROM {quote(schema or 'public')}.{quote(name)};")
        yield f"GRANT SELECT ON {view} TO {quote(role)};\n"
