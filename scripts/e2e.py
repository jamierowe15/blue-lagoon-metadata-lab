# SPDX-License-Identifier: MIT
"""Run the whole platform and check it from the outside.

On GitHub, sign-in tokens come from GitHub. Anywhere else, a small stand-in
issuer hands them out. Needs PostgreSQL, Terraform and the programs in bin/.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import psycopg
from rdflib import Graph

from evidence import record
from lagoon.graph import downstream
from lagoon.models import Source
from lagoon.scan import columns, scan_all
from lagoon.sdk import LagoonClient, LagoonError, github_token

ROOT = Path(__file__).parents[1]
BIN = ROOT / "bin"
TERRAFORM = os.environ.get("TERRAFORM", "terraform")

# Written by hand from seed.py. The classifier never sees this answer key.
EXPECTED = {
    "mandeville-clinic.patients.full_name": "Person Name",
    "mandeville-clinic.patients.dob": "Date of Birth",
    "mandeville-clinic.patients.sin": "Social Insurance Number",
    "mandeville-clinic.patients.contact": "Email",
    "falmouth-orders.orders.customerEmail": "Email",
    "falmouth-orders.orders.delivery_tel": "Phone",
    "kingston-payments.accounts.last_name": "Person Name",
    "kingston-payments.accounts.mobile": "Phone",
    "kingston-payments.payments.instrument": "Payment Card",
    "kingston-payments.customer_contacts.last_name": "Person Name",
    "kingston-payments.customer_contacts.reach_at": "Email",
}
HIDDEN = {
    "kingston-payments.customer_contacts.contact_key",
    "kingston-payments.campaign_audience.audience_key",
    "kingston-payments.campaign_audience.greeting",
}
results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(record(name, bool(ok), detail))


def run(*command: str, ok: tuple = (0,), **env: str) -> subprocess.CompletedProcess:
    done = subprocess.run(command, cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True)
    print(done.stdout + done.stderr, flush=True)
    if done.returncode not in ok:
        raise SystemExit(f"{' '.join(command)} stopped with code {done.returncode}")
    return done


def lagoon(*args: str) -> subprocess.CompletedProcess:
    return run(sys.executable, "-m", "lagoon.cli", *args)


def terraform(*args: str, ok: tuple = (0,)) -> subprocess.CompletedProcess:
    return run(TERRAFORM, "-chdir=onboarding", *args, "-no-color", "-input=false", ok=ok, LAGOON_TOKEN=github_token())


def status(client: LagoonClient, path: str, token: str | None) -> int:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = urllib.request.Request(client.url + path, headers=headers)
    try:
        with urllib.request.urlopen(request, context=client._tls, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def start(work: Path) -> list[subprocess.Popen]:
    """Start the API over TLS, with a private certificate made for this run."""
    started = []
    run("bash", "scripts/certs.sh", str(work))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        host = "https://token.actions.githubusercontent.com"
        os.environ.update(LAGOON_ISSUER=host, LAGOON_JWKS_URL=f"{host}/.well-known/jwks")
    else:
        host = "http://127.0.0.1:8099"
        started.append(subprocess.Popen([BIN / "lagoon-dev-issuer"]))
        os.environ.update(
            LAGOON_ISSUER=host, LAGOON_JWKS_URL=f"{host}/jwks", GITHUB_REPOSITORY_ID="1",
            ACTIONS_ID_TOKEN_REQUEST_URL=f"{host}/token?repository_id=1&workflow=lab",
            ACTIONS_ID_TOKEN_REQUEST_TOKEN="local")
    os.environ.update(LAGOON_URL="https://localhost:8443", LAGOON_CA_FILE=str(work / "ca.crt"))
    log = (ROOT / "out" / "api.log").open("w")
    started.append(subprocess.Popen(
        [BIN / "lagoon-api"], cwd=ROOT, stdout=log, stderr=log,
        env={**os.environ, "LAGOON_TLS_CERT": str(work / "tls.crt"), "LAGOON_TLS_KEY": str(work / "tls.key")}))

    # Point Terraform at the provider we just built, not at a registry.
    config = work / "terraform.rc"
    config.write_text('provider_installation {\n'
                      f'  dev_overrides {{ "jamierowe15/lagoon" = "{BIN}" }}\n'
                      '  direct {}\n}\n')
    os.environ["TF_CLI_CONFIG_FILE"] = str(config)

    client = LagoonClient.from_env()
    for _ in range(40):
        try:
            if status(client, "/readyz", None) == 200:
                return started
        except urllib.error.URLError:
            pass
        if started[-1].poll() is not None:
            break
        time.sleep(0.5)
    print((ROOT / "out" / "api.log").read_text())
    raise SystemExit("the API did not start")


def check_sign_in(client: LagoonClient) -> None:
    good = github_token()
    head, body, signature = good.split(".")
    forged = ".".join((head, body, signature[:-8] + ("A" * 8 if signature[-8:] != "A" * 8 else "B" * 8)))
    answers = {
        "good": status(client, "/v1/sources", good),
        "none": status(client, "/v1/sources", None),
        "other audience": status(client, "/v1/sources", github_token("someone-else")),
        "forged": status(client, "/v1/sources", forged),
    }
    want = {"good": 200, "none": 401, "other audience": 401, "forged": 401}
    print(answers)
    check("federated-sign-in", answers == want, "a real token is accepted, 3 kinds of bad token are refused")


def check_onboarding(client: LagoonClient) -> None:
    lagoon("validate")
    terraform("apply", "-auto-approve")
    names = {r["name"] for r in client.records("sources")}
    want = {p.stem for p in (ROOT / "onboarding" / "sources").glob("*.yaml")}
    check("terraform-onboards", names == want, f"{len(names)} sources from YAML")
    check("terraform-no-drift", terraform("plan", "-detailed-exitcode", ok=(0, 2)).returncode == 0)

    # Break it by hand, then let Terraform notice and repair it.
    client.delete("sources", "falmouth-orders")
    noticed = terraform("plan", "-detailed-exitcode", ok=(0, 2)).returncode == 2
    terraform("apply", "-auto-approve")
    repaired = client.get("sources", "falmouth-orders")["body"]["domain"] == "Sales"
    check("terraform-repairs", noticed and repaired)

    term = client.get("terms", "Email")
    client.put("terms", "Email", term["body"], version=term["version"])
    try:
        client.put("terms", "Email", term["body"], version=term["version"])
        refused = False
    except LagoonError as exc:
        refused = exc.status == 412
    check("no-lost-updates", refused)


def check_scan(client: LagoonClient) -> dict[str, dict]:
    lagoon("scan")
    catalogs = {r["name"]: r["body"] for r in client.records("catalogs")}
    found = dict(columns(catalogs))
    tagged = {p: c["label"] for p, c in found.items() if c["status"] == "tagged"}
    check("harvest", len(catalogs) == len(list(client.records("sources"))),
          f"{len(found)} columns from {len(catalogs)} sources")
    # Only our own sources are compared, so adding yours does not break this.
    ours = {p: v for p, v in tagged.items() if p.split(".")[0] in {e.split(".")[0] for e in EXPECTED}}
    mistakes = len(ours.items() ^ EXPECTED.items())
    check("classification", ours == EXPECTED, f"{len(ours)} sensitive columns, {mistakes} mistakes")
    check("human-decision", found["mandeville-clinic.patients.email_opt_in"]["status"] == "decided")
    dump = json.dumps(catalogs)
    leaks = re.findall(r"\d{3}-555-\d{4}|\b4\d{15}\b|\b0\d{8}\b|\w+\.\w+\d+@example\.com", dump)
    check("no-raw-data", not leaks)
    restricted = {c["path"] for c in client.columns(sensitivity="Restricted")}
    check("sdk-search", restricted >= {"mandeville-clinic.patients.sin", "kingston-payments.payments.instrument"},
          f"{len(restricted)} restricted columns")
    return catalogs


def check_least_privilege() -> None:
    # Turn the read-only session off first, so this tests the login's own rights.
    with psycopg.connect(os.environ["KINGSTON_PAYMENTS_DSN"]) as db:
        db.execute("SET default_transaction_read_only = off")
        db.commit()
        try:
            db.execute("DELETE FROM payments")
            blocked = False
        except psycopg.errors.InsufficientPrivilege:
            blocked = True
        db.rollback()
    check("least-privilege", blocked, "the scanner's login cannot delete data")


def check_change_detection(client: LagoonClient) -> None:
    with psycopg.connect(os.environ["ADMIN_DSN"], autocommit=True) as db:
        db.execute("ALTER TABLE accounts ADD COLUMN backup_email text")
        try:
            lagoon("scan", "--only", "kingston-payments")
        finally:
            db.execute("ALTER TABLE accounts DROP COLUMN backup_email")
    lagoon("scan", "--only", "kingston-payments")
    seen = {(c["path"], c["change"]) for c in client.changes()}
    path = "kingston-payments.accounts.backup_email"
    check("change-detection", {(path, "column_added"), (path, "column_removed")} <= seen)
    actors = {e["actor"] for e in client.audit()}
    check("audit-trail", actors and all(a.startswith("github|") for a in actors), "every change has a named identity")


def check_meaning() -> None:
    lagoon("lineage")
    lagoon("graph")
    lagoon("export")
    findings = json.loads((ROOT / "out" / "findings.json").read_text())
    hidden = {f["column"] for f in findings["hidden_sensitive"]}
    check("lineage", hidden == HIDDEN, f"{len(hidden)} hidden sensitive columns found through lineage")
    personal = len(findings["personal_data"])
    check("ontology-search", personal >= 10, f"{personal} columns hold personal information")
    check("governance-rules", findings["conforms"], f"{findings['facts']} facts pass every rule")
    impact = downstream(Graph().parse(ROOT / "out" / "graph.ttl"), "falmouth-orders.orders.customerEmail")
    check("impact-analysis", len(impact) == 3, f"changing one column affects {len(impact)} others")
    exported = json.loads((ROOT / "out" / "collibra-import.json").read_text())
    check("collibra-export", sum(i.get("type", {}).get("name") == "Column" for i in exported) > 25)


def check_masking() -> None:
    """Apply the script, then look at the data the way an analyst would."""
    lagoon("protect", "--role", "analyst")
    script = (ROOT / "out" / "protect-kingston-payments.sql").read_text()
    with psycopg.connect(os.environ["ADMIN_DSN"], autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = 'analyst'").fetchone():
            db.execute("CREATE ROLE analyst")
        db.execute(script)
        db.execute("SET ROLE analyst")
        empty, spend = db.execute(
            "SELECT count(audience_key) + count(greeting), count(spend) FROM masked.campaign_audience").fetchone()
        try:
            db.execute("SELECT * FROM campaign_audience")
            closed = False
        except psycopg.errors.InsufficientPrivilege:
            closed = True
    protected = json.loads((ROOT / "out" / "findings.json").read_text())["protected"]
    check("masking", empty == 0 and spend > 0 and closed and protected.keys() >= HIDDEN | EXPECTED.keys(),
          f"{len(protected)} columns are left empty for analysts, the hidden ones too")


def check_scale(client: LagoonClient, count: int = 1000, broken: int = 10) -> None:
    """Onboard, scan and publish many small sources, some of them broken."""
    import sqlite3
    from concurrent.futures import ThreadPoolExecutor
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(16) as pool:
        sources = []
        for i in range(count):
            path = Path(folder, f"{i}.db")
            if i >= broken:
                db = sqlite3.connect(path)
                db.execute("CREATE TABLE people (id INTEGER, email TEXT)")
                db.executemany("INSERT INTO people VALUES (?, ?)", [(n, f"p{n}@example.com") for n in range(20)])
                db.commit()
                db.close()
            sources.append(Source(f"scale-{i}", "scale@example.com", "Test", "sqlite", {"location": str(path)}))
        list(pool.map(lambda s: client.put("sources", s.name, s.body()), sources))
        begin = time.perf_counter()
        done = list(scan_all(sources, []))
        good = [r for r in done if r.catalog]
        list(pool.map(lambda r: client.put("catalogs", r.source.name, r.catalog), good))
        seconds = time.perf_counter() - begin
        stored = sum(1 for _ in client.columns(q="scale-", label="Email"))
        list(pool.map(lambda s: client.delete("sources", s.name), sources))
    check("scale", len(good) == stored == count - broken,
          f"{count} sources in {seconds:.1f}s, {broken} broken ones did not stop the rest")


def check_operations(client: LagoonClient) -> None:
    with urllib.request.urlopen(client.url + "/metrics", context=client._tls, timeout=10) as response:
        text = response.read().decode()
    (ROOT / "out" / "metrics.txt").write_text(text)
    lint = subprocess.run(["promtool", "check", "metrics"], input=text, capture_output=True, text=True)
    print(lint.stdout + lint.stderr)
    check("metrics", lint.returncode == 0 and "lagoon_last_scan_timestamp_seconds" in text)


def main() -> int:
    (ROOT / "out").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        started = start(Path(folder))
        try:
            client = LagoonClient.from_env()
            check_sign_in(client)
            check_onboarding(client)
            check_scan(client)
            check_least_privilege()
            check_change_detection(client)
            check_meaning()
            check_masking()
            check_scale(client)
            check_operations(client)
        finally:
            for process in started:
                process.terminate()
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
