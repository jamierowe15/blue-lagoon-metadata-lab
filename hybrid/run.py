# SPDX-License-Identifier: MIT
"""Catalogue an on-site database and Azure Storage together, then prove it.

Runs on a machine outside Azure. hybrid/start.bat prepares everything first.
"""
import csv
import io
import json
import os
import random
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import sqlglot
import yaml
from azure.core.exceptions import HttpResponseError
from psycopg import sql
from rdflib import Graph
from sqlglot import exp

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from e2e import lagoon, start  # noqa: E402

from lagoon.connectors.azureblob import connect  # noqa: E402
from lagoon.graph import downstream  # noqa: E402
from lagoon.onboard import load_source  # noqa: E402
from lagoon.scan import columns  # noqa: E402
from lagoon.sdk import LagoonClient  # noqa: E402

HERE = ROOT / "hybrid"
CLOUD_EMAIL = "negril-exports.orders.customer_email"
FOLLOW_KEY = "portland-branch.member_followups.follow_key"
results: list[tuple[str, bool, str]] = []


def check(title: str, ok: bool, detail: str = "") -> None:
    results.append((title, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {title}. {detail}", flush=True)


def seed(db: psycopg.Connection) -> None:
    random.seed(1494)
    db.execute("DROP TABLE IF EXISTS member_followups, members")
    db.execute("CREATE TABLE members (member_id integer PRIMARY KEY, full_name text NOT NULL, mobile text)")
    for i in range(1, 41):
        name = random.choice(["Asha", "Marlon", "Keisha", "Devon"]) + " " + random.choice(["Reid", "Grant", "Brown"])
        db.execute("INSERT INTO members VALUES (%s, %s, %s)", (i, name, f"876-555-01{random.randint(0, 99):02d}"))


def run_pipeline(db: psycopg.Connection, container) -> int:
    """Bring the Azure file on site, run the pipeline, and drop the copy."""
    text = container.download_blob("orders.csv").readall().decode("utf-8")
    rows = list(csv.reader(io.StringIO(text)))
    db.execute("CREATE SCHEMA staging")
    db.execute(sql.SQL("CREATE TABLE staging.orders ({})").format(
        sql.SQL(", ").join(sql.SQL("{} text").format(sql.Identifier(h)) for h in rows[0])))
    marks = sql.SQL(", ").join([sql.Placeholder()] * len(rows[0]))
    with db.cursor() as cursor:
        cursor.executemany(sql.SQL("INSERT INTO staging.orders VALUES ({})").format(marks), rows[1:])
    # The pipeline names whole systems. Here, each one is a schema.
    statement = sqlglot.parse_one((HERE / "pipelines" / "member_followups.sql").read_text(), dialect="postgres")
    for table in statement.find_all(exp.Table):
        table.set("db", exp.to_identifier({"portland-branch": "public", "negril-exports": "staging"}[table.db]))
    db.execute(statement.sql(dialect="postgres"))
    db.execute("DROP SCHEMA staging CASCADE")
    return db.execute("SELECT count(*) FROM member_followups").fetchone()[0]


def grant_reader(db: psycopg.Connection) -> None:
    if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = 'branch_reader'").fetchone():
        db.execute("CREATE ROLE branch_reader LOGIN")
    db.execute(sql.SQL("ALTER ROLE branch_reader PASSWORD {}").format(sql.Literal(os.environ["READER_PASSWORD"])))
    db.execute("GRANT USAGE ON SCHEMA public TO branch_reader")
    db.execute("GRANT SELECT ON members, member_followups TO branch_reader")


def check_borders(db: psycopg.Connection, container) -> None:
    listening = db.execute("SHOW listen_addresses").fetchone()[0]
    check("The on-site database is closed to the network", listening in ("localhost", "127.0.0.1"),
          f"It only answers on {listening}")
    with psycopg.connect(os.environ["PORTLAND_BRANCH_DSN"]) as reader:
        try:
            reader.execute("DELETE FROM members")
            blocked = False
        except psycopg.errors.InsufficientPrivilege:
            blocked = True
        reader.rollback()
    check("The scanner cannot change on-site data", blocked, "Its login may only read")
    try:
        container.upload_blob("intruder.csv", b"x")
        blocked = False
    except HttpResponseError as exc:
        blocked = exc.status_code == 403
    check("The scanner cannot change data in Azure", blocked, "Its pass may only read, and expires in two hours")


def check_catalogue() -> None:
    client = LagoonClient.from_env()
    for term in yaml.safe_load((ROOT / "onboarding" / "glossary.yaml").read_text(encoding="utf-8")):
        client.put("terms", term["name"], term)
    lagoon("register", *(str(p) for p in sorted((HERE / "sources").glob("*.yaml"))))
    lagoon("scan")
    lagoon("lineage", "--pipelines", str(HERE / "pipelines"))
    lagoon("graph")

    catalogs = {r["name"]: r["body"] for r in client.records("catalogs")}
    found = dict(columns(catalogs))
    tagged = {p for p, c in found.items() if c["status"] == "tagged"}
    check("One catalogue holds both sides", set(catalogs) == {"portland-branch", "negril-exports"},
          f"{len(found)} columns, on site and in Azure")
    check("Sensitive data was found on both sides", {CLOUD_EMAIL, "portland-branch.members.full_name"} <= tagged,
          f"{len(tagged)} columns were labelled")
    findings = json.loads((ROOT / "out" / "findings.json").read_text())
    crossed = {"column": FOLLOW_KEY, "origin": CLOUD_EMAIL, "term": "Email"} in findings["hidden_sensitive"]
    check("Lineage crosses from Azure to the on-site database", crossed,
          "follow_key looks harmless, but it was built from an email address stored in Azure")
    impact = downstream(Graph().parse(ROOT / "out" / "graph.ttl"), CLOUD_EMAIL)
    check("A change in Azure shows what it affects on site", impact == [FOLLOW_KEY], f"{len(impact)} on-site column")
    dump = json.dumps(catalogs)
    check("The catalogue holds no raw data", not re.search(r"\d{3}-555-\d{4}|\w+\.\w+\d+@example\.com", dump),
          "Only names, types and labels were saved")


def write_report(path: Path) -> None:
    # LAGOON_BLOB_URL points at a stand-in, so the report must not claim more.
    cloud = "a stand-in for Azure Storage" if os.environ.get("LAGOON_BLOB_URL") else "real Azure Storage"
    lines = ["# Hybrid run", "",
             f"Run on {datetime.now(UTC).date().isoformat()}, on a personal computer, with {cloud}. "
             "Unlike the main checklist, this one is not run by GitHub, because half of it is not in the cloud. "
             "All data is invented.", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {title} | {'PASS' if ok else 'FAIL'} | {detail} |" for title, ok, detail in results]
    lines += ["", "How it works: [hybrid.md](hybrid.md)"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    (ROOT / "out").mkdir(exist_ok=True)
    container = connect(load_source(HERE / "sources" / "negril-exports.yaml"))
    with psycopg.connect(os.environ["ADMIN_DSN"], autocommit=True) as db, tempfile.TemporaryDirectory() as folder:
        seed(db)
        print(f"{run_pipeline(db, container)} rows built on site from Azure data")
        grant_reader(db)
        check_borders(db, container)
        started = start(Path(folder))
        try:
            check_catalogue()
        finally:
            for process in started:
                process.terminate()
    write_report(Path(sys.argv[1]))
    return 0 if len(results) == 8 and all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
