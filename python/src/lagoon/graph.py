# SPDX-License-Identifier: MIT
"""Turn the catalogue into a knowledge graph that can answer questions."""
from importlib import resources
from urllib.parse import quote

from pyshacl import validate
from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import PROV, SKOS

from .scan import columns

NS = Namespace("https://github.com/jamierowe15/blue-lagoon-metadata-lab/ontology#")


def read(name: str) -> str:
    return resources.files("lagoon.semantics").joinpath(name).read_text(encoding="utf-8")


def node(kind: str, name: str) -> URIRef:
    return URIRef(f"urn:lagoon:{kind}:{quote(name, safe='')}")


def build(sources: list[dict], catalogs: dict[str, dict], terms: list[dict],
          lineage: dict[str, list[dict]]) -> Graph:
    g = Graph()
    g.parse(data=read("ontology.ttl"), format="turtle")
    g.bind("", NS)

    for term in terms:
        t = node("term", term["name"])
        g.add((t, RDF.type, NS.BusinessTerm))
        g.add((t, SKOS.prefLabel, Literal(term["name"])))
        g.add((t, RDFS.label, Literal(term["name"])))
        g.add((t, SKOS.definition, Literal(term["definition"])))
        if term.get("broader"):
            g.add((t, SKOS.broader, node("term", term["broader"])))

    for source in sources:
        s = node("source", source["name"])
        g.add((s, RDF.type, NS.DataSource))
        g.add((s, RDFS.label, Literal(source["name"])))
        g.add((s, NS.owner, Literal(source["owner"])))
        g.add((s, NS.domain, Literal(source["domain"])))
        for table in catalogs.get(source["name"], {"tables": []})["tables"]:
            path = f"{source['name']}.{table['name']}"
            t = node("table", path)
            g.add((s, NS.hasTable, t))
            g.add((t, RDF.type, NS.Table))
            g.add((t, RDFS.label, Literal(path)))
            for column in table["columns"]:
                g.add((t, NS.hasColumn, node("column", f"{path}.{column['name']}")))

    for path, column in columns(catalogs):
        c = node("column", path)
        g.add((c, RDF.type, NS.Column))
        g.add((c, RDFS.label, Literal(path)))
        g.add((c, NS.sensitivity, NS[column["sensitivity"]]))
        g.add((c, NS.status, Literal(column["status"])))
        if column["label"] and column["status"] != "review":
            t = node("term", column["label"])
            g.add((t, RDF.type, NS.BusinessTerm))
            g.add((c, NS.means, t))

    for edges in lineage.values():
        for edge in edges:
            g.add((node("column", edge["to"]), PROV.wasDerivedFrom, node("column", edge["from"])))
    return g


def check(g: Graph) -> tuple[bool, str]:
    """Test the graph against the governance rules in shapes.ttl."""
    conforms, _, report = validate(g, shacl_graph=Graph().parse(data=read("shapes.ttl"), format="turtle"))
    return conforms, report


def ask(g: Graph, query: str) -> list[dict]:
    return [{str(k): str(v) for k, v in row.asdict().items()} for row in g.query(read(f"{query}.rq"))]


def downstream(g: Graph, column: str) -> list[str]:
    """Everything built from this column, so a change can be planned."""
    start = node("column", column)
    return sorted(str(g.value(c, RDFS.label)) for c in g.transitive_subjects(PROV.wasDerivedFrom, start)
                  if c != start)
