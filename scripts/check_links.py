#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check that every link between pages in this repository opens something."""

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r'\]\(([^)\s]+)[^)]*\)|(?:href|src)="([^"]+)"')
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)


def anchors(page):
    """Return the heading anchors GitHub makes for a page."""
    found = set()
    for title in re.findall(r"^#{1,6} (.+)$", CODE.sub("", page.read_text("utf-8")), re.M):
        slug = re.sub(r"[^\w\- ]", "", title.strip().lower())
        found.add(slug.replace(" ", "-"))
    return found


def main():
    names = subprocess.run(
        ["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    checked, broken = 0, []
    for page in (ROOT / name for name in names if name):
        for match in LINK.finditer(CODE.sub("", page.read_text("utf-8"))):
            link = match[1] or match[2]
            if re.match(r"[a-z]+:", link):
                continue
            checked += 1
            path, _, anchor = unquote(link).partition("#")
            target = (page.parent / path) if path else page
            if not target.exists():
                broken.append(f"{page.relative_to(ROOT)}: {link}")
            elif anchor and target.suffix == ".md" and anchor not in anchors(target):
                broken.append(f"{page.relative_to(ROOT)}: {link} (no such heading)")
    print(f"{checked} links checked, {len(broken)} broken")
    print("\n".join(broken))
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
