"""Human decisions on columns the classifier could not settle.

Owners write these in onboarding/decisions.yaml and a second person approves.
Git keeps the history, and every decision names its change record.
"""
from dataclasses import dataclass
from pathlib import Path

import yaml


class DecisionError(ValueError):
    """A decision breaks the rules."""


@dataclass
class Decision:
    column: str
    label: str | None
    reason: str
    decided_by: str
    approved_by: str
    change: str


def load(path: Path, rules: dict) -> list[Decision]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    labels = {r["label"] for r in rules["rules"]}
    decisions = []
    for item in raw:
        try:
            decision = Decision(**item)
        except TypeError as exc:
            raise DecisionError(f"{item}: {exc}") from exc
        if decision.label is not None and decision.label not in labels:
            raise DecisionError(f"{decision.column}: unknown label '{decision.label}'")
        if not decision.reason or not str(decision.change).startswith("CHG-"):
            raise DecisionError(f"{decision.column}: a reason and a CHG- number are required")
        # Nobody may lower the protection on data without a second person.
        if not decision.approved_by or decision.approved_by == decision.decided_by:
            raise DecisionError(f"{decision.column}: someone else must approve this")
        decisions.append(decision)
    return decisions


def apply(source: str, catalog: dict, decisions: list[Decision], rules: dict) -> None:
    sensitivity = {r["label"]: r["sensitivity"] for r in rules["rules"]}
    by_column = {d.column: d for d in decisions}
    for table in catalog["tables"]:
        for column in table["columns"]:
            decision = by_column.get(f"{source}.{table['name']}.{column['name']}")
            if decision is None:
                continue
            column["label"] = decision.label
            column["sensitivity"] = sensitivity.get(decision.label, "Internal")
            column["status"] = "decided"
            column["evidence"] = [f"{decision.change}: {decision.reason}"]
