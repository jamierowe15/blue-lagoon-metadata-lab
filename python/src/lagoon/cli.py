# SPDX-License-Identifier: MIT
"""Command line: lagoon validate | try | register | scan | lineage | graph | protect | export | token"""
import argparse
import json
import sys
from pathlib import Path

import yaml

from . import collibra, decisions, graph, lineage, onboard, protect
from .classify import load_rules
from .models import Source
from .scan import columns, scan_all
from .sdk import AUDIENCE, LagoonClient, github_token


def bodies(client: LagoonClient, kind: str) -> dict[str, dict]:
    return {r["name"]: r["body"] for r in client.records(kind)}


def validate(args) -> int:
    sources = onboard.load_all(args.folder / "sources") + onboard.load_all(args.folder / "cloud")
    settled = decisions.load(args.folder / "decisions.yaml", load_rules())
    terms = yaml.safe_load((args.folder / "glossary.yaml").read_text(encoding="utf-8"))
    missing = {t["broader"] for t in terms if t.get("broader")} - {t["name"] for t in terms}
    if missing:
        raise onboard.OnboardingError(f"glossary.yaml: broader terms that do not exist: {sorted(missing)}")
    print(f"{len(sources)} sources, {len(terms)} terms and {len(settled)} decisions are valid")
    return 0


def register(args) -> int:
    """Onboard named source files without Terraform. Used for one-off runs."""
    client = LagoonClient.from_env()
    for path in args.files:
        source = onboard.load_source(path)
        client.put("sources", source.name, source.body())
        print(f"registered {source.name}")
    return 0


def try_source(args) -> int:
    """Scan one source file and show the result, without saving it anywhere."""
    source = onboard.load_source(args.file)
    settled = decisions.load(args.folder / "decisions.yaml", load_rules())
    [result] = scan_all([source], settled)
    if result.error:
        print(f"FAILED {source.name}: {result.error}", file=sys.stderr)
        return 1
    for path, column in columns({source.name: result.catalog}):
        print(f"{column['status']:<8} {column['label'] or '-':<24} {path}")
    return 0 if result.catalog["tables"] else 1


def scan(args) -> int:
    client = LagoonClient.from_env()
    sources = [Source(**body) for body in bodies(client, "sources").values()]
    if args.only:
        sources = [s for s in sources if s.name in args.only]
    if not sources:
        print("FAILED: there are no onboarded sources to scan", file=sys.stderr)
        return 1
    settled = decisions.load(args.folder / "decisions.yaml", load_rules())
    failed, seen = 0, {}
    for result in scan_all(sources, settled):
        if result.error:
            failed += 1
            print(f"FAILED {result.source.name}: {result.error}", file=sys.stderr)
            continue
        client.put("catalogs", result.source.name, result.catalog)
        seen[result.source.name] = result.catalog
        print(f"scanned {result.source.name}: {len(result.catalog['tables'])} tables")
    for column in decisions.unused(settled, seen):
        print(f"WARNING: decisions.yaml settles {column}, which is not there anymore", file=sys.stderr)
    return 1 if failed else 0


def trace(args) -> int:
    client = LagoonClient.from_env()
    for name, edges in lineage.from_folder(args.pipelines, bodies(client, "catalogs")).items():
        client.put("lineage", name, {"edges": edges})
        print(f"{name}: {len(edges)} column links")
    return 0


def build_graph(args) -> int:
    client = LagoonClient.from_env()
    g = graph.build(list(bodies(client, "sources").values()), bodies(client, "catalogs"),
                    list(bodies(client, "terms").values()),
                    {name: body["edges"] for name, body in bodies(client, "lineage").items()})
    conforms, report = graph.check(g)
    findings = {"facts": len(g), "conforms": conforms,
                "personal_data": graph.ask(g, "personal_data"),
                "hidden_sensitive": graph.ask(g, "hidden_sensitive")}
    args.out.mkdir(parents=True, exist_ok=True)
    g.serialize(args.out / "graph.ttl", format="turtle")
    (args.out / "findings.json").write_text(json.dumps(findings, indent=2), encoding="utf-8")
    print(f"{len(g)} facts, {len(findings['personal_data'])} columns hold personal information")
    for f in findings["hidden_sensitive"]:
        print(f"hidden: {f['column']} was built from {f['origin']} ({f['term']})")
    if not conforms:
        print(report, file=sys.stderr)
    return 0 if conforms else 1


def protect_sources(args) -> int:
    """Write the masking script for every PostgreSQL source. A person reads it and applies it."""
    client = LagoonClient.from_env()
    path = args.out / "findings.json"
    if not path.exists():
        # Without the graph, columns found through lineage would be left open.
        print("FAILED: run 'lagoon graph' first, so hidden columns are covered too", file=sys.stderr)
        return 1
    findings = json.loads(path.read_text(encoding="utf-8"))
    catalogs = bodies(client, "catalogs")
    reasons = protect.covered(catalogs, [f["column"] for f in findings["hidden_sensitive"]])
    for source in bodies(client, "sources").values():
        if source["type"] == "postgres" and source["name"] in catalogs:
            text = protect.script(source["name"], catalogs[source["name"]], reasons, args.role)
            (args.out / f"protect-{source['name']}.sql").write_text(text, encoding="utf-8")
            print(f"wrote protect-{source['name']}.sql")
    path.write_text(json.dumps({**findings, "protected": reasons}, indent=2), encoding="utf-8")
    print(f"{len(reasons)} columns are left empty for {args.role}")
    return 0


def export(args) -> int:
    client = LagoonClient.from_env()
    items = collibra.export(list(bodies(client, "sources").values()), bodies(client, "catalogs"),
                            list(bodies(client, "terms").values()))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "collibra-import.json").write_text(json.dumps(items, indent=2), encoding="utf-8")
    print(f"{len(items)} resources exported")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="lagoon", description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("onboarding"))
    parser.add_argument("--out", type=Path, default=Path("out"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate").set_defaults(run=validate)
    p = commands.add_parser("try")
    p.add_argument("file", type=Path)
    p.set_defaults(run=try_source)
    p = commands.add_parser("register")
    p.add_argument("files", nargs="+", type=Path)
    p.set_defaults(run=register)
    p = commands.add_parser("scan")
    p.add_argument("--only", nargs="*")
    p.set_defaults(run=scan)
    p = commands.add_parser("lineage")
    p.add_argument("--pipelines", type=Path, default=Path("pipelines"))
    p.set_defaults(run=trace)
    commands.add_parser("graph").set_defaults(run=build_graph)
    p = commands.add_parser("protect")
    p.add_argument("--role", default="analyst")
    p.set_defaults(run=protect_sources)
    commands.add_parser("export").set_defaults(run=export)
    p = commands.add_parser("token")
    p.add_argument("--audience", default=AUDIENCE)
    p.set_defaults(run=lambda a: print(github_token(a.audience)) or 0)
    args = parser.parse_args()
    try:
        return args.run(args)
    except (onboard.OnboardingError, decisions.DecisionError) as exc:
        print(f"Not valid: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
