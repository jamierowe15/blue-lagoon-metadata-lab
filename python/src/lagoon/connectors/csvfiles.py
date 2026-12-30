# SPDX-License-Identifier: MIT
"""Treat a folder of CSV files as a source: one file is one table."""
import csv
from collections.abc import Iterable
from pathlib import Path

from ..models import Column, Source, Table


def scan(source: Source, sample_rows: int) -> list[Table]:
    folder = Path(source.settings["location"])
    if not folder.is_dir():
        raise FileNotFoundError(f"{source.name}: no folder at {folder}")
    tables = []
    for path in sorted(folder.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            tables.append(read_table(path.stem, handle, sample_rows))
    return tables


def read_table(name: str, lines: Iterable[str], sample_rows: int) -> Table:
    reader = csv.DictReader(lines)
    headers = list(reader.fieldnames or [])
    samples: dict[str, list[str]] = {h: [] for h in headers}
    has_blank = dict.fromkeys(headers, False)
    count = 0
    for row in reader:
        count += 1
        for h in headers:
            if not row[h]:
                has_blank[h] = True
            elif count <= sample_rows:
                samples[h].append(row[h])
    # CSV has no types, so every column is honestly reported as text.
    return Table(name, count, [Column(h, "text", has_blank[h], samples[h]) for h in headers])
