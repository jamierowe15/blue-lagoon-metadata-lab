# SPDX-License-Identifier: MIT
from pathlib import Path

import pytest

from lagoon import decisions
from lagoon.classify import load_rules
from lagoon.onboard import OnboardingError, load_all, load_source, validate

GOOD = {"name": "demo", "owner": "a@example.com", "domain": "Demo", "type": "csv",
        "settings": {"location": "x"}}
FOLDER = Path(__file__).parents[2] / "onboarding"


def test_every_source_file_in_this_repo_is_valid():
    assert len(load_all(FOLDER / "sources")) >= 3
    assert len(load_all(FOLDER / "cloud")) == 2


def test_all_problems_are_reported_together():
    problems = validate({"name": "Bad Name", "owner": "nobody", "domain": "D", "type": "fax", "settings": {"a": 1}})
    assert len(problems) == 3


@pytest.mark.parametrize("settings", [
    {"dsn_env": "postgresql://user:pw@host/db"}, {"dsn_env": "lowercase"}])
def test_secrets_are_refused(settings):
    problems = validate({**GOOD, "type": "postgres", "settings": settings})
    assert any("not the secret itself" in p for p in problems)


@pytest.mark.parametrize("raw", [None, "text", [], {**GOOD, "settings": "text"}])
def test_strange_files_are_reported_not_crashed(raw):
    assert validate(raw)


def test_file_name_must_match_source_name(tmp_path):
    path = tmp_path / "other.yaml"
    path.write_text("name: demo\nowner: a@example.com\ndomain: D\ntype: csv\nsettings: {location: x}\n")
    with pytest.raises(OnboardingError, match="file name"):
        load_source(path)


@pytest.mark.parametrize("change,message", [
    ({"approved_by": "a@example.com"}, "someone else"),
    ({"label": "Nonsense"}, "unknown label"),
    ({"change": ""}, "CHG-"),
])
def test_decisions_need_approval_reason_and_real_label(tmp_path, change, message):
    import yaml
    item = {"column": "a.b.c", "label": None, "reason": "because", "decided_by": "a@example.com",
            "approved_by": "b@example.com", "change": "CHG-0001", **change}
    path = tmp_path / "decisions.yaml"
    path.write_text(yaml.safe_dump([item]))
    with pytest.raises(decisions.DecisionError, match=message):
        decisions.load(path, load_rules())


def test_a_column_cannot_be_decided_twice(tmp_path):
    import yaml
    item = {"column": "a.b.c", "label": None, "reason": "because", "decided_by": "a@example.com",
            "approved_by": "b@example.com", "change": "CHG-0001"}
    path = tmp_path / "decisions.yaml"
    path.write_text(yaml.safe_dump([item, {**item, "label": "Email"}]))
    with pytest.raises(decisions.DecisionError, match="twice"):
        decisions.load(path, load_rules())


def test_a_decision_about_a_missing_column_is_noticed():
    made = [decisions.Decision(c, None, "because", "a@example.com", "b@example.com", "CHG-0001")
            for c in ("shop.t.kept", "shop.t.renamed", "elsewhere.t.c")]
    catalogs = {"shop": {"tables": [{"name": "t", "columns": [{"name": "kept"}]}]}}
    assert decisions.unused(made, catalogs) == ["shop.t.renamed"]
