# SPDX-License-Identifier: MIT
"""Build the checklist from recorded evidence. A claim without proof fails."""
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]


def evidence() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "evidence").glob("*.json")}


def last_success(workflow: str) -> str | None:
    """The newest successful run of a workflow that needs a cloud account."""
    if not os.environ.get("GH_TOKEN"):
        return None
    done = subprocess.run(["gh", "run", "list", "--workflow", workflow, "--status", "success", "--limit", "1",
                           "--json", "url,createdAt"], capture_output=True, text=True)
    runs = json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else []
    return f"[run on {runs[0]['createdAt'][:10]}]({runs[0]['url']})" if runs else None


def judge(item: dict, found: dict[str, dict]) -> tuple[str, str]:
    if "workflow" in item:
        run = last_success(item["workflow"])
        return ("PASS", run) if run else ("NOT RUN", "needs your cloud account, see docs/cloud.md")
    missing = [c for c in item["checks"] if c not in found]
    if missing:
        return "FAIL", "did not run: " + ", ".join(missing)
    failed = [c for c in item["checks"] if not found[c]["ok"]]
    if failed:
        return "FAIL", "failed: " + ", ".join(failed)
    return "PASS", "; ".join(d for c in item["checks"] if (d := found[c]["detail"])) or "tests passed"


def main() -> int:
    areas = yaml.safe_load((ROOT / "capabilities.yaml").read_text(encoding="utf-8"))
    found, totals, lines, page = evidence(), {"PASS": 0, "FAIL": 0, "NOT RUN": 0}, [], []
    for area, items in areas.items():
        lines += [f"\n### {area}\n", "| Capability | Result | Proof | Code |", "|---|---|---|---|"]
        for item in items:
            result, proof = judge(item, found)
            if not (ROOT / item["where"]).exists():
                result, proof = "FAIL", "the code is missing"
            totals[result] += 1
            page.append({"area": area, "title": item["title"], "where": item["where"],
                         "result": result, "proof": proof})
            lines.append(f"| {item['title']} | {result} | {proof.replace('|', '/')} | `{item['where']}` |")
    # The website shows the same list. See site/checklist.html.
    (ROOT / "checklist.json").write_text(json.dumps({"checks": len(found), "items": page}, indent=1), encoding="utf-8")
    print("## Blue Lagoon checklist\n")
    print(f"**{totals['PASS']} passed, {totals['FAIL']} failed, {totals['NOT RUN']} not run yet.** "
          f"Built from {len(found)} checks in this run.")
    print("\n".join(lines))
    return 1 if totals["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
