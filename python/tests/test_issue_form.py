# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))

from issue_form import parse, reply  # noqa: E402
from lagoon.onboard import validate  # noqa: E402

BODY = """### Source name

montego-bookings

### Owner

bookings@example.com

### Domain

Travel

### Type

csv

### Settings

location: samples/montego

### Description

_No response_
"""


def test_a_filled_form_becomes_a_valid_source():
    source = parse(BODY.replace("\n", "\r\n"))
    assert validate(source) == []
    assert source["settings"] == {"location": "samples/montego"}
    assert "description" not in source
    assert "compare/onboard/montego-bookings" in reply(source, [], "me/repo")


def test_hostile_or_broken_answers_are_refused():
    for old, new in [("montego-bookings", "../../etc/x"), ("montego-bookings", "a; rm -rf /"),
                     ("location: samples/montego", "location: [unclosed"), ("csv", "carrier pigeon")]:
        source = parse(BODY.replace(old, new))
        problems = validate(source)
        assert problems and "not ready" in reply(source, problems, "me/repo")
    assert validate(parse(""))
