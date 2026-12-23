# Blue Lagoon Metadata Lab

[![lab](https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml/badge.svg)](https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml)
![Go](https://img.shields.io/badge/Go-API%20%2B%20Terraform%20provider-00ADD8)
![Python](https://img.shields.io/badge/Python-scanner%20%2B%20SDK-3776AB)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A platform that finds out what data an organization has, what it means, where it came from and how sensitive it is. Data owners add their own sources by filling in a form. Everything after that is automatic.

Named after the Blue Lagoon in Portland, Jamaica, which is much deeper than it looks.

**See it work:** open the [latest run](https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml) and scroll to the checklist. It is built from checks that ran, not written by hand. All data is invented.

## What it catches

A marketing table has a column called `greeting`. Its name says nothing, and its values look like ordinary text. The classifier passes it as harmless.

The knowledge graph disagrees. It reads the pipeline SQL and sees that `greeting` was built from a customer's last name, two steps back. It also finds `audience_key`, which is an email address in disguise.

```
hidden: kingston-payments.campaign_audience.audience_key was built from falmouth-orders.orders.customerEmail (Email)
hidden: kingston-payments.campaign_audience.greeting was built from kingston-payments.accounts.last_name (Person Name)
```

## How it fits together

```mermaid
flowchart LR
  F[Form or YAML file<br/>from a data owner] --> T[Terraform<br/>custom provider, Go]
  T --> A[Catalogue API<br/>Go + PostgreSQL]
  S[Scanner<br/>Python] --> A
  D[(PostgreSQL, SQLite, CSV<br/>Databricks, Azure Storage)] --> S
  P[Pipeline SQL] --> L[Lineage] --> A
  A --> G[Knowledge graph<br/>ontology + rules]
  I[GitHub or Kubernetes<br/>identity] -. short-lived tokens .-> A
```

| Folder | What is inside |
|---|---|
| `onboarding/` | What data owners edit: sources, glossary, decisions, access rules |
| `go/` | Catalogue API, Go client, Terraform provider |
| `python/` | Scanner, connectors, SDK, lineage, knowledge graph |
| `pipelines/` | The SQL that lineage is read from |
| `deploy/` | Containers, Kubernetes, Azure, alerts |
| `scripts/` | The end-to-end checks and the checklist |

## Try it

**Add a source.** Open an issue with the *Onboard a data source* form. A workflow checks it, explains anything that is wrong, and prepares a branch. When the pull request is merged, Terraform registers the source and the next scan reads it.

**Use the SDK.**

```python
from lagoon.sdk import LagoonClient

for column in LagoonClient.from_env().columns(sensitivity="Restricted"):
    print(column["path"])
```

**Run everything.** Go to Actions, choose *lab*, then *Run workflow*. Nothing needs to be installed.

## Limits

- Classification is measured on a small set of invented columns. Real data would be messier.
- The scanner samples the first 50 rows, so it can miss rare values.
- The 1,000-source test uses tiny databases on one machine. It proves failures are contained and nothing is lost. It does not prove performance on large systems.
- Lineage reads `CREATE TABLE ... AS SELECT` only.
- The Collibra export follows the documented import layout, but has not been loaded into a real Collibra.
- Azure and Databricks scans need a cloud account, so they run separately. See [docs/cloud.md](docs/cloud.md).

More: [design decisions](docs/decisions.md) | [runbook](docs/runbook.md) | [contributing](CONTRIBUTING.md)
