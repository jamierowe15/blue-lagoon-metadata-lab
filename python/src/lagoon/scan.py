# SPDX-License-Identifier: MIT
"""Scan many sources at once and describe what was found, without raw data."""
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from .classify import classify, load_rules
from .connectors import scan as read_source
from .decisions import Decision, apply
from .models import Source


@dataclass
class Result:
    source: Source
    catalog: dict | None = None
    error: str | None = None


def scan_one(source: Source, rules: dict, decisions: list[Decision]) -> Result:
    # One broken source must not stop the others.
    try:
        tables = read_source(source)
    except Exception as exc:
        # Only the error type: driver messages can include login details.
        return Result(source, error=type(exc).__name__)
    catalog = {"tables": [{
        "name": t.name, "row_count": t.row_count,
        "columns": [describe(c, rules) for c in t.columns],
    } for t in tables]}
    apply(source.name, catalog, decisions, rules)
    return Result(source, catalog)


def scan_all(sources: list[Source], decisions: list[Decision], workers: int = 16) -> Iterator[Result]:
    """Threads fit here because scanning is mostly waiting for databases."""
    rules = load_rules()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(scan_one, s, rules, decisions) for s in sources]
        for job in as_completed(jobs):
            yield job.result()


def describe(column, rules: dict) -> dict:
    # Fields are listed one by one so that samples can never slip through.
    found = classify(column, rules)
    return {
        "name": column.name, "data_type": column.data_type, "nullable": column.nullable,
        "label": found.label, "sensitivity": found.sensitivity,
        "score": found.score, "status": found.status, "evidence": found.evidence,
    }


def columns(catalogs: dict[str, dict]) -> Iterator[tuple[str, dict]]:
    """Yield (path, column) for every column, e.g. 'clinic.patients.sin'."""
    for source, catalog in catalogs.items():
        for table in catalog["tables"]:
            for column in table["columns"]:
                yield f"{source}.{table['name']}.{column['name']}", column
