# SPDX-License-Identifier: MIT
"""Record which checks really ran, so the checklist cannot claim more.

    python scripts/evidence.py go-tests -- go test ./...
"""
import json
import subprocess
import sys
from pathlib import Path

FOLDER = Path(__file__).parents[1] / "evidence"


def record(check: str, ok: bool, detail: str = "") -> bool:
    FOLDER.mkdir(exist_ok=True)
    (FOLDER / f"{check}.json").write_text(json.dumps({"ok": ok, "detail": detail}), encoding="utf-8")
    print(f"[{'PASS' if ok else 'FAIL'}] {check} {detail}", flush=True)
    return ok


if __name__ == "__main__":
    name, _, *command = sys.argv[1:]
    code = subprocess.run(command, check=False).returncode
    record(name, code == 0)
    sys.exit(code)
