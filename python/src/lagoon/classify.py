# SPDX-License-Identifier: MIT
"""Decide what a column holds from its name and a sample of its values."""
import re
from dataclasses import dataclass
from datetime import date
from importlib import resources

import yaml

from .models import Column


def luhn_ok(digits: str) -> bool:
    """Checksum used by payment cards and Canadian SINs."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def digits_only(value: str) -> str:
    return re.sub(r"[ -]", "", value)


def is_email(value: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", value))


def is_phone(value: str) -> bool:
    return bool(re.fullmatch(r"(\+?1[ .-]?)?(\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}", value))


def is_sin(value: str) -> bool:
    d = digits_only(value)
    return bool(re.fullmatch(r"[0-9]{9}", d)) and luhn_ok(d)


def is_card(value: str) -> bool:
    d = digits_only(value)
    return bool(re.fullmatch(r"[0-9]{13,19}", d)) and luhn_ok(d)


def is_date(value: str) -> bool:
    try:
        date.fromisoformat(value[:10])
        return True
    except ValueError:
        return False


CHECKS = {"email": is_email, "phone": is_phone, "sin": is_sin, "card": is_card, "date": is_date}


@dataclass
class Classification:
    label: str | None
    sensitivity: str
    score: float
    status: str          # tagged, review or none
    evidence: list[str]  # why, in words a data owner can read


def load_rules() -> dict:
    text = resources.files("lagoon").joinpath("rules.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def name_matches(column_name: str, patterns: list[str]) -> str | None:
    """Match whole words: 'sin' matches 'client_sin' but not 'business'."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1_\2", column_name)
    normal = "_" + re.sub(r"[^a-z0-9]+", "_", spaced.lower()) + "_"
    return next((p for p in patterns if f"_{p}_" in normal), None)


def classify(column: Column, config: dict) -> Classification:
    best = Classification(None, "Internal", 0.0, "none", [])
    for rule in config["rules"]:
        score, evidence = 0.0, []
        hit = name_matches(column.name, rule["names"])
        if hit:
            score += rule["name_points"]
            evidence.append(f"column name contains '{hit}'")
        if rule.get("value_check") and column.samples:
            check = CHECKS[rule["value_check"]]
            passed = sum(check(v) for v in column.samples)
            if passed / len(column.samples) >= config["value_match_ratio"]:
                score += rule["value_points"]
                evidence.append(
                    f"{passed} of {len(column.samples)} sampled values pass the "
                    f"{rule['value_check']} check")
        score = round(score, 2)
        if score > best.score and score >= config["review_at"]:
            status = "tagged" if score >= config["tag_at"] else "review"
            best = Classification(rule["label"], rule["sensitivity"], score, status, evidence)
    return best
