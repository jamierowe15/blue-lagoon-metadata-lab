# SPDX-License-Identifier: MIT
import pytest

from lagoon.classify import classify, load_rules, luhn_ok, name_matches
from lagoon.models import Column

RULES = load_rules()


def run(name, samples):
    return classify(Column(name, "text", True, samples), RULES)


def test_luhn_accepts_valid_and_rejects_one_changed_digit():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")


@pytest.mark.parametrize("name,expected", [
    ("sin", True), ("client_sin", True), ("clientSin", True),
    ("business_unit", False), ("single", False)])
def test_name_matches_whole_words_only(name, expected):
    assert bool(name_matches(name, ["sin"])) is expected


def test_values_reveal_what_a_vague_name_hides():
    result = run("contact", ["a@example.com", "b@example.com"])
    assert (result.label, result.status) == ("Email", "tagged")


def test_misleading_name_goes_to_review_instead_of_being_tagged():
    result = run("email_opt_in", ["0", "1", "1"])
    assert (result.label, result.status) == ("Email", "review")


def test_nine_digit_reference_is_not_a_sin():
    assert run("tracking_ref", ["123456789", "111222333", "987654321"]).status == "none"


def test_ordinary_date_is_not_a_birth_date():
    assert run("opened_on", ["2020-01-01", "2021-05-06"]).status == "none"


def test_a_few_bad_values_do_not_block_a_match():
    samples = ["a@example.com"] * 9 + ["unknown"]
    assert run("contact", samples).status == "tagged"


def test_empty_column_is_judged_on_its_name():
    assert run("email", []).status == "review"
