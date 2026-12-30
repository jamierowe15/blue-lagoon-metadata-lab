# SPDX-License-Identifier: MIT
"""Read CSV files from an Azure Storage container.

No account key is ever used. On GitHub, DefaultAzureCredential signs in as a
federated identity that can only read. From a machine outside Azure, a short
read-only pass can be given instead, in the file named by LAGOON_AZURE_PASS_FILE.
"""
import io
import os
from pathlib import Path, PurePosixPath

from ..models import Source, Table
from .csvfiles import read_table

MAX_BYTES = 50 * 1024 * 1024


def connect(source: Source):
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import ContainerClient

    account = os.environ[source.settings["account_env"]]
    url = os.environ.get("LAGOON_BLOB_URL") or f"https://{account}.blob.core.windows.net"
    pass_file = os.environ.get("LAGOON_AZURE_PASS_FILE")
    credential = Path(pass_file).read_text(encoding="utf-8").strip() if pass_file else DefaultAzureCredential()
    return ContainerClient(url, source.settings["container"], credential=credential)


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
