# SPDX-License-Identifier: MIT
"""Cloud connectors against stand-ins. The real services have their own workflows."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from lagoon.connectors import azureblob, databricks
from lagoon.models import Source


@pytest.fixture
def workspace(monkeypatch):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            seen.append(self.headers["Authorization"])
            if "/sql/statements/slow" in self.path:
                return self.reply({"status": {"state": "SUCCEEDED"}, "result": {"data_array": [["7"]]}})
            column = {"name": "c_phone", "type_text": "STRING", "nullable": True}
            if "page_token" in self.path:
                return self.reply({"tables": [{"name": "second", "columns": [column]}]})
            return self.reply({"tables": [{"name": "odd`name", "columns": [column]}], "next_page_token": "2"})

        def do_POST(self):
            statement = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["statement"]
            seen.append(statement)
            if "COUNT" in statement:
                return self.reply({"statement_id": "slow", "status": {"state": "PENDING"}})
            self.reply({"status": {"state": "SUCCEEDED"}, "result": {"data_array": [["416-555-0100"], [None]]}})

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("H", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("T", "token")
    monkeypatch.setenv("W", "warehouse")
    monkeypatch.setattr(databricks.time, "sleep", lambda _: None)
    yield seen
    server.shutdown()


def test_databricks_reads_every_page_and_waits_for_slow_queries(workspace):
    source = Source("lake", "a@example.com", "D", "databricks",
                    {"host_env": "H", "token_env": "T", "warehouse_env": "W", "schema": "main.sales"})
    tables = databricks.scan(source, 50)
    assert [t.name for t in tables] == ["odd`name", "second"]
    assert tables[0].row_count == 7
    assert tables[0].columns[0].samples == ["416-555-0100"]
    assert workspace[0] == "Bearer token"
    assert "`main`.`sales`.`odd``name`" in workspace[2]


def test_azure_reads_csv_files_only():
    class Container:
        def list_blobs(self):
            return [SimpleNamespace(name="2026/orders.csv", size=10), SimpleNamespace(name="notes.txt", size=10)]

        def download_blob(self, name):
            assert name == "2026/orders.csv"
            return SimpleNamespace(readall=lambda: b"email\na@example.com\n")

    source = Source("blob", "a@example.com", "D", "azureblob", {"account_env": "A", "container": "c"})
    [table] = azureblob.scan(source, 50, Container())
    assert (table.name, table.row_count, table.columns[0].samples) == ("2026/orders", 1, ["a@example.com"])
