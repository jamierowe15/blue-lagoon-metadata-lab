"""Read CSV files from an Azure Storage container.

There is no key or password here. DefaultAzureCredential uses whoever is
signed in, which on GitHub is a federated identity that can only read.
"""
import io
import os
from pathlib import PurePosixPath

from ..models import Source, Table
from .csvfiles import read_table

MAX_BYTES = 50 * 1024 * 1024


def connect(source: Source):
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import ContainerClient

    account = os.environ[source.settings["account_env"]]
    return ContainerClient(f"https://{account}.blob.core.windows.net",
                           source.settings["container"], credential=DefaultAzureCredential())


def scan(source: Source, sample_rows: int, container=None) -> list[Table]:
    container = container or connect(source)
    tables = []
    for blob in container.list_blobs():
        if not blob.name.endswith(".csv"):
            continue
        if blob.size > MAX_BYTES:
            raise ValueError(f"{blob.name} is larger than {MAX_BYTES} bytes")
        text = container.download_blob(blob.name).readall().decode("utf-8")
        name = str(PurePosixPath(blob.name).with_suffix(""))
        tables.append(read_table(name, io.StringIO(text, newline=""), sample_rows))
    return tables
