# SPDX-License-Identifier: MIT
"""The shapes of data passed between the parts of the scanner."""
from dataclasses import asdict, dataclass, field


@dataclass
class Column:
    name: str
    data_type: str
    nullable: bool
    # Held in memory for classification only. It is never saved or sent.
    samples: list[str] = field(default_factory=list, repr=False)


@dataclass
class Table:
    name: str
    row_count: int
    columns: list[Column]


@dataclass
class Source:
    name: str
    owner: str
    domain: str
    type: str
    settings: dict[str, str]
    description: str = ""

    def body(self) -> dict:
        return asdict(self)
