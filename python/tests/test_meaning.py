# SPDX-License-Identifier: MIT
"""Lineage and the knowledge graph."""
from pathlib import Path

import pytest

from lagoon import collibra, graph, lineage

PIPELINES = Path(__file__).parents[2] / "pipelines"


def column(name, label=None, sensitivity="Internal", status="none"):
    return {"name": name, "data_type": "text", "nullable": True, "label": label,
            "sensitivity": sensitivity, "score": 1, "status": status, "evidence": []}


def table(name, *columns):
    return {"name": name, "row_count": 1, "columns": list(columns)}


CATALOGS = {
    "falmouth-orders": {"tables": [table(
        "orders", column("order_id"), column("customerEmail", "Email", "Confidential", "tagged"), column("total"))]},
    "kingston-payments": {"tables": [
        table("accounts", column("account_id"), column("last_name", "Person Name", "Confidential", "tagged")),
        table("customer_contacts", column("account_id"),
              column("last_name", "Person Name", "Confidential", "tagged"),
              column("reach_at", "Email", "Confidential", "tagged"), column("contact_key"),
              column("last_order_total")),
        table("campaign_audience", column("audience_key"), column("greeting"), column("spend"))]},
}
SOURCES = [{"name": n, "owner": "a@example.com", "domain": "D", "type": "csv", "description": "d"} for n in CATALOGS]
TERMS = [{"name": "Personal Information", "definition": "d"},
         {"name": "Contact Detail", "definition": "d", "broader": "Personal Information"},
         {"name": "Email", "definition": "d", "broader": "Contact Detail"},
         {"name": "Person Name", "definition": "d", "broader": "Personal Information"}]


@pytest.fixture(scope="module")
def links():
    return lineage.from_folder(PIPELINES, CATALOGS)


@pytest.fixture(scope="module")
def built(links):
    return graph.build(SOURCES, CATALOGS, TERMS, links)


def test_lineage_crosses_systems_and_functions(links):
    pairs = {(e["from"], e["to"]) for e in links["customer_contacts"]}
    assert ("falmouth-orders.orders.customerEmail", "kingston-payments.customer_contacts.contact_key") in pairs
    assert ("kingston-payments.accounts.last_name", "kingston-payments.customer_contacts.last_name") in pairs
    assert len(pairs) == 5


def test_lineage_sees_through_a_with_clause(links):
    pairs = {(e["from"], e["to"]) for e in links["campaign_audience"]}
    assert ("kingston-payments.customer_contacts.last_name", "kingston-payments.campaign_audience.greeting") in pairs
    assert len(pairs) == 3


def test_other_statements_are_refused():
    with pytest.raises(ValueError):
        lineage.edges("DELETE FROM a", CATALOGS)


def test_personal_data_is_found_through_the_hierarchy(built):
    found = {r["column"] for r in graph.ask(built, "personal_data")}
    assert "falmouth-orders.orders.customerEmail" in found
    assert "falmouth-orders.orders.total" not in found


def test_hidden_sensitive_columns_are_found_two_steps_away(built):
    found = {r["column"].split(".", 1)[1] for r in graph.ask(built, "hidden_sensitive")}
    assert found == {"customer_contacts.contact_key", "campaign_audience.audience_key", "campaign_audience.greeting"}


def test_impact_of_a_change(built):
    assert len(graph.downstream(built, "falmouth-orders.orders.customerEmail")) == 3


def test_governance_rules_pass_and_can_fail(built):
    assert graph.check(built)[0]
    no_owner = [{**SOURCES[0], "owner": "nobody"}, SOURCES[1]]
    assert not graph.check(graph.build(no_owner, CATALOGS, TERMS, {}))[0]
    undefined = {"s": {"tables": [table("t", column("x", "Mystery", "Restricted", "tagged"))]}}
    assert not graph.check(graph.build([{**SOURCES[0], "name": "s"}], undefined, TERMS, {}))[0]
    unexplained = {"s": {"tables": [table("t", column("x", None, "Restricted", "tagged"))]}}
    assert not graph.check(graph.build([{**SOURCES[0], "name": "s"}], unexplained, TERMS, {}))[0]


def test_collibra_export_covers_everything():
    items = collibra.export(SOURCES, CATALOGS, TERMS)
    kinds = [i.get("type", {}).get("name") for i in items]
    assert (kinds.count("Column"), kinds.count("Table"), kinds.count("Business Term")) == (13, 4, 4)
