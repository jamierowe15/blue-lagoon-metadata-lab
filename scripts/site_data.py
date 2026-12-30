# SPDX-License-Identifier: MIT
"""Turn the results of a real run into the data behind the live map.

    python scripts/site_data.py out site/data.json
"""
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from rdflib import RDF, RDFS, Graph, Namespace
from rdflib.namespace import PROV

NS = Namespace("https://github.com/jamierowe15/blue-lagoon-metadata-lab/ontology#")


def main(results: Path, target: Path) -> None:
    g = Graph().parse(results / "graph.ttl")
    findings = json.loads((results / "findings.json").read_text(encoding="utf-8"))
    details = {i["identifier"]["name"]: i["attributes"]
               for i in json.loads((results / "collibra-import.json").read_text(encoding="utf-8"))
               if i.get("type", {}).get("name") == "Column"}

    def label(item) -> str | None:
        found = g.value(item, RDFS.label)
        return str(found) if found else None

    columns = []
    for table in sorted(g.subjects(RDF.type, NS.Table), key=label):
        source, name = label(table).split(".", 1)
        for column in sorted(g.objects(table, NS.hasColumn), key=label):
            path = label(column)
            attributes = details.get(path, {})
            columns.append({
                "path": path, "source": source, "table": name,
                "name": path.removeprefix(f"{source}.{name}."),
                "type": attributes.get("Technical Data Type", [{"value": ""}])[0]["value"],
                "why": attributes.get("Description", [{"value": ""}])[0]["value"],
                "sensitivity": str(g.value(column, NS.sensitivity)).rsplit("#", 1)[-1],
                "status": str(g.value(column, NS.status)),
                "term": label(g.value(column, NS.means)) if g.value(column, NS.means) else None,
                "from": sorted(label(o) for o in g.objects(column, PROV.wasDerivedFrom)),
            })
    target.write_text(json.dumps({
        "date": datetime.now(UTC).date().isoformat(),
        "run": os.environ.get("RUN_URL", ""),
        "facts": findings["facts"],
        "personal": sorted({f["column"] for f in findings["personal_data"]}),
        "masked": sorted(findings.get("protected", [])),
        "hidden": sorted({f["column"] for f in findings["hidden_sensitive"]}),
        "columns": columns,
    }, indent=1), encoding="utf-8")
    print(f"{len(columns)} columns written to {target}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
