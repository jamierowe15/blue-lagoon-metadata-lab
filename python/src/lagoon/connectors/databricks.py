# SPDX-License-Identifier: MIT
"""Read table structure and a small sample from Databricks Unity Catalog."""
import json
import os
import time
import urllib.parse
import urllib.request

from ..models import Column, Source, Table


def quote(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


class Workspace:
    """The two Databricks APIs this connector needs."""

    def __init__(self, host: str, token: str, warehouse: str):
        self.host = host.rstrip("/")
        self.token = token
        self.warehouse = warehouse

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(
            self.host + path, method=method,
            data=json.dumps(body).encode() if body else None,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)

    def tables(self, catalog: str, schema: str) -> list[dict]:
        found, page = [], ""
        while True:
            query = {"catalog_name": catalog, "schema_name": schema}
            if page:
                query["page_token"] = page
            reply = self.call("GET", "/api/2.1/unity-catalog/tables?" + urllib.parse.urlencode(query))
            found += reply.get("tables", [])
            page = reply.get("next_page_token", "")
            if not page:
                return found

    def query(self, statement: str) -> list[list]:
        reply = self.call("POST", "/api/2.0/sql/statements", {
            "warehouse_id": self.warehouse, "statement": statement, "wait_timeout": "30s"})
        # A sleeping warehouse can take a few minutes to wake up.
        deadline = time.monotonic() + 300
        while reply["status"]["state"] in ("PENDING", "RUNNING"):
            if time.monotonic() > deadline:
                raise TimeoutError("the SQL warehouse did not answer in time")
            time.sleep(5)
            reply = self.call("GET", f"/api/2.0/sql/statements/{reply['statement_id']}")
        if reply["status"]["state"] != "SUCCEEDED":
            raise RuntimeError("the query failed: " + reply["status"]["state"])
        return reply.get("result", {}).get("data_array") or []


def scan(source: Source, sample_rows: int) -> list[Table]:
    s = source.settings
    workspace = Workspace(*(os.environ[s[k]] for k in ("host_env", "token_env", "warehouse_env")))
    catalog, schema = s["schema"].split(".")
    tables = []
    for info in workspace.tables(catalog, schema):
        columns = [Column(c["name"], c["type_text"].lower(), c.get("nullable", True))
                   for c in info.get("columns", [])]
        if not columns:
            continue
        target = ".".join(quote(p) for p in (catalog, schema, info["name"]))
        fields = ", ".join(quote(c.name) for c in columns)
        # Names are quoted above, because they cannot be query parameters.
        rows = workspace.query(f"SELECT {fields} FROM {target} LIMIT {int(sample_rows)}")  # noqa: S608
        count = workspace.query(f"SELECT COUNT(*) FROM {target}")  # noqa: S608
        for i, column in enumerate(columns):
            column.samples = [str(row[i]) for row in rows if row[i] is not None]
        tables.append(Table(info["name"], int(count[0][0]), columns))
    return tables
