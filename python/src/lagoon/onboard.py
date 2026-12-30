# SPDX-License-Identifier: MIT
"""Load and check source files, so an owner can onboard without code."""
import re
from pathlib import Path

import yaml

from .models import Source

REQUIRED = ("name", "owner", "domain", "type", "settings")
ALLOWED = REQUIRED + ("description",)
# What each source type needs. A setting ending in _env holds the name of an
# environment variable, never the secret itself.
SETTINGS = {
    "sqlite": {"location"},
    "csv": {"location"},
    "postgres": {"dsn_env"},
    "databricks": {"host_env", "token_env", "warehouse_env", "schema"},
    "azureblob": {"account_env", "container"},
}


class OnboardingError(ValueError):
    """A source file breaks an onboarding rule."""


def validate(raw: object) -> list[str]:
    """Return every problem at once, so owners do not fix them one by one."""
    if not isinstance(raw, dict):
        return ["the file must contain 'field: value' lines"]
    problems = [f"missing field '{f}'" for f in REQUIRED if not raw.get(f)]
    problems += [f"unknown field '{f}'" for f in raw if f not in ALLOWED]
    if raw.get("name") and not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", str(raw["name"])):
        problems.append("name must be lowercase letters, digits and dashes")
    if raw.get("owner") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(raw["owner"])):
        problems.append("owner must be an email address")

    kind, settings = raw.get("type"), raw.get("settings") or {}
    if not isinstance(settings, dict):
        return [*problems, "settings must contain 'field: value' lines"]
    if kind and kind not in SETTINGS:
        return [*problems, f"type '{kind}' is not supported, use one of {sorted(SETTINGS)}"]
    if kind:
        problems += [f"type '{kind}' needs the setting '{s}'"
                     for s in sorted(SETTINGS[kind]) if not settings.get(s)]
        problems += [f"unknown setting '{s}'" for s in settings if s not in SETTINGS[kind]]
    for key, value in settings.items():
        if str(key).endswith("_env") and not re.fullmatch(r"[A-Z][A-Z0-9_]*", str(value)):
            problems.append(f"{key} must be the name of an environment variable, not the secret itself")
        elif re.search(r"://[^/\s]*:[^/\s]*@", str(value)):
            problems.append(f"{key} contains a password")
    return problems


def load_source(path: Path) -> Source:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    problems = validate(raw)
    if raw and isinstance(raw, dict) and raw.get("name") != path.stem:
        problems.append(f"the file name must match the source name: {raw.get('name')}.yaml")
    if problems:
        raise OnboardingError(f"{path.name}: " + "; ".join(problems))
    return Source(**raw)


def load_all(folder: Path) -> list[Source]:
    return [load_source(p) for p in sorted(folder.glob("*.yaml"))]
