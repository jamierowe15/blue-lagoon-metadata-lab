# SPDX-License-Identifier: MIT
"""Export the catalogue in the JSON layout of Collibra's Import API.

Collibra needs a licence, so this file has not been loaded into a real
Collibra. The layout follows its public documentation.
"""

COMMUNITY = "Blue Lagoon"


def export(sources: list[dict], catalogs: dict[str, dict], terms: list[dict]) -> list[dict]:
    out = [{"resourceType": "Community", "identifier": {"name": COMMUNITY}}, domain("Glossary", "Glossary")]
    for term in terms:
        out.append(asset(term["name"], "Glossary", "Business Term", {"Definition": term["definition"]}))
    for source in sources:
        name = source["name"]
        out.append(domain(name, "Physical Data Dictionary"))
        for table in catalogs.get(name, {"tables": []})["tables"]:
            out.append(asset(f"{name}.{table['name']}", name, "Table",
                             {"Description": source["description"], "Row Count": table["row_count"]}))
            for column in table["columns"]:
                out.append(asset(f"{name}.{table['name']}.{column['name']}", name, "Column", {
                    "Technical Data Type": column["data_type"],
                    "Data Classification": column["sensitivity"],
                    "Description": "; ".join(column["evidence"]) or "No sensitive data found",
                }))
    return out


def domain(name: str, kind: str) -> dict:
    return {"resourceType": "Domain", "type": {"name": kind},
            "identifier": {"name": name, "community": {"name": COMMUNITY}}}


def asset(name: str, parent: str, kind: str, attributes: dict) -> dict:
    return {"resourceType": "Asset", "type": {"name": kind}, "displayName": name.rsplit(".", 1)[-1],
            "identifier": {"name": name, "domain": {"name": parent, "community": {"name": COMMUNITY}}},
            "attributes": {k: [{"value": str(v)}] for k, v in attributes.items() if v != ""}}
