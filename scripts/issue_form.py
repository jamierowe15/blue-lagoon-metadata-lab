# SPDX-License-Identifier: MIT
"""Turn an onboarding issue into a source file, or explain what is wrong.

The issue is written by someone we may not know, so its text is only ever
treated as data. It is read from a file and never placed in a command.
"""
import json
import os
import re
import sys
from pathlib import Path

import yaml

from lagoon.onboard import validate

FIELDS = {"Source name": "name", "Owner": "owner", "Domain": "domain",
          "Type": "type", "Settings": "settings", "Description": "description"}
ORDER = ("name", "owner", "domain", "type", "description", "settings")


def parse(body: str) -> dict:
    """GitHub writes each answer under a '### Label' heading."""
    found = {}
    for part in re.split(r"^### ", body.replace("\r", ""), flags=re.M)[1:]:
        label, _, answer = part.partition("\n")
        field, answer = FIELDS.get(label.strip()), answer.strip()
        if field and answer and answer != "_No response_":
            found[field] = answer
    if "settings" in found:
        try:
            found["settings"] = yaml.safe_load(found["settings"])
        except yaml.YAMLError:
            found["settings"] = "not readable"
    return {f: found[f] for f in ORDER if f in found}


def reply(source: dict, problems: list[str], repository: str) -> str:
    if problems:
        return ("This source is not ready yet. Edit the issue to fix:\n\n"
                + "\n".join(f"- {p.replace('`', '')}" for p in problems) + "\n")
    name = source["name"]
    return (f"`{name}` passes every onboarding rule.\n\n"
            f"Next: [open the pull request](https://github.com/{repository}/compare/onboard/{name}?expand=1). "
            "Once it is reviewed and merged, Terraform adds the source and the next scan reads it.\n")


def main() -> int:
    issue = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["issue"]
    source = parse(issue["body"] or "")
    problems = validate(source)
    Path("reply.md").write_text(reply(source, problems, os.environ["GITHUB_REPOSITORY"]), encoding="utf-8")
    if not problems:
        # The name passed a strict pattern, so it is safe as a file name.
        path = Path("onboarding", "sources", f"{source['name']}.yaml")
        path.write_text(yaml.safe_dump(source, sort_keys=False), encoding="utf-8")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"name={source['name']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
