# SPDX-License-Identifier: MIT
import os

import psycopg
import pytest

from lagoon.protect import covered, script


def column(name, sensitivity="Internal", status="none", label=None):
    return {"name": name, "sensitivity": sensitivity, "status": status, "label": label}


CATALOG = {"tables": [
    {"name": "people", "columns": [
        column("id"), column("mail", "Confidential", "tagged", "Email"),
        column("maybe", "Confidential", "review", "Date of Birth"),
        column("opt_in", status="decided"), column("code")]},
    {"name": "sales.odd\"name", "columns": [column('a"; DROP TABLE people; --')]},
]}
REASONS = covered({"shop": CATALOG}, ["shop.people.code"])


def test_covers_found_hidden_and_undecided_columns():
    assert REASONS == {"shop.people.mail": "Email", "shop.people.maybe": "waiting for a decision",
                       "shop.people.code": "built from sensitive data"}


def test_names_cannot_escape_into_the_sql():
    text = script("shop", CATALOG, REASONS, 'x"; DROP ROLE admin; --')
    assert '"a""; DROP TABLE people; --"' in text
    assert '"x""; DROP ROLE admin; --"' in text
    assert 'FROM "sales"."odd""name"' in text


@pytest.mark.skipif("ADMIN_DSN" not in os.environ and "LAGOON_TEST_DSN" not in os.environ, reason="needs PostgreSQL")
def test_an_analyst_sees_empty_columns_and_no_tables():
    with psycopg.connect(os.environ.get("ADMIN_DSN") or os.environ["LAGOON_TEST_DSN"]) as db:
        db.execute("CREATE ROLE protect_test")
        db.execute("CREATE TABLE people (id int, mail text, maybe date, opt_in int, code text)")
        db.execute("INSERT INTO people VALUES (1, 'a@example.com', '2000-01-01', 0, 'abc')")
        text = script("shop", {"tables": CATALOG["tables"][:1]}, REASONS, "protect_test")
        # Inside this test's own transaction, so nothing is left behind. Twice, because scans repeat.
        for _ in range(2):
            db.execute(text.replace("BEGIN;", "").replace("COMMIT;", ""))
        db.execute("ALTER TABLE people ADD COLUMN added_later text DEFAULT 'secret'")
        db.execute("SET ROLE protect_test")
        assert db.execute("SELECT * FROM masked.people").fetchall() == [(1, None, None, 0, None)]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("SELECT * FROM people")
        db.rollback()
