# SPDX-License-Identifier: MIT
import json
import sqlite3

from lagoon.decisions import Decision
from lagoon.models import Source
from lagoon.scan import columns, scan_all


def make_db(path):
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE "odd ""name" (email TEXT NOT NULL, note TEXT)')
    db.execute('INSERT INTO "odd ""name" VALUES (?, ?)', ("secret@example.com", "private note"))
    db.commit()
    db.close()


def source(name, location):
    return Source(name, "a@example.com", "D", "sqlite", {"location": str(location)})


def test_scan_finds_structure_and_never_keeps_values(tmp_path):
    make_db(tmp_path / "x.db")
    [result] = scan_all([source("demo", tmp_path / "x.db")], [])
    found = dict(columns({"demo": result.catalog}))
    assert found['demo.odd "name.email']["label"] == "Email"
    assert found['demo.odd "name.email']["nullable"] is False
    text = json.dumps(result.catalog)
    assert "secret@example.com" not in text and "private note" not in text


def test_one_broken_source_does_not_stop_the_rest(tmp_path):
    make_db(tmp_path / "x.db")
    results = scan_all([source("gone", tmp_path / "no.db"), source("demo", tmp_path / "x.db")], [])
    assert {r.source.name: r.error for r in results} == {"gone": "FileNotFoundError", "demo": None}


def test_a_decision_overrules_the_classifier(tmp_path):
    make_db(tmp_path / "x.db")
    decision = Decision('demo.odd "name.email', None, "test data", "a", "b", "CHG-1")
    [result] = scan_all([source("demo", tmp_path / "x.db")], [decision])
    column = result.catalog["tables"][0]["columns"][0]
    assert (column["status"], column["sensitivity"]) == ("decided", "Internal")
