# SPDX-License-Identifier: MIT
"""One connector per source type. Each has a scan(source, sample_rows) function.

To support a new type, write that function and add it to CONNECTORS.
Cloud connectors load on first use, so their libraries stay optional.
"""
from importlib import import_module

from ..models import Source, Table

CONNECTORS = {
    "sqlite": "sqlite",
    "csv": "csvfiles",
    "postgres": "postgres",
    "databricks": "databricks",
    "azureblob": "azureblob",
}
SAMPLE_ROWS = 50


def scan(source: Source) -> list[Table]:
    module = import_module(f".{CONNECTORS[source.type]}", __name__)
    return module.scan(source, SAMPLE_ROWS)
