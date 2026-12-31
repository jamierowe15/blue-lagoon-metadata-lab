<!-- SPDX-License-Identifier: MIT -->

<a href="../../go/internal/store/store.go"><img src="../assets/hero-postgresql.svg" width="100%" alt="Open the code"></a>

# PostgreSQL

PostgreSQL has two jobs here: it stores the catalogue, and it is one of the sources being scanned.

| Table | What it holds |
|---|---|
| `records` | Sources, terms, scans and lineage, each with a version number |
| `changes` | What was different between two scans |
| `audit` | Who did what, and when |

**All or nothing.** A record, its history and its audit entry are saved together, so the history can never disagree with the data.

**Analysts get views.** Sensitive columns are empty in them, and the tables behind them stay closed.

**The scanner can only read.** Its login has no right to change data, and every run tries a delete to prove it.

## Open it

- [How masking works](../tour/mask.md)
- [The scanner for PostgreSQL](../../python/src/lagoon/connectors/postgres.py)
- [Why PostgreSQL and not a graph database](../decisions.md#5-postgresql-holds-the-catalogue-and-the-graph-is-built-from-it)

---

[Front page](../../README.md) · [Back: Kubernetes](kubernetes.md)
