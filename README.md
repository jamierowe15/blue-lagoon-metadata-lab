<p align="center">
  <a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/"><img src="docs/assets/banner.svg" width="100%" alt="Blue Lagoon. Find the sensitive data that does not look sensitive. A line on a depth chart traces a column called audience_key back to customerEmail."></a>
</p>

<p align="center">
  <a href="https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml"><img alt="Lab status" src="https://img.shields.io/github/actions/workflow/status/jamierowe15/blue-lagoon-metadata-lab/lab.yml?branch=main&style=for-the-badge&label=lab&labelColor=07324A&color=1B93A8"></a>
  <a href="go"><img alt="Go" src="https://img.shields.io/badge/Go-07324A?style=for-the-badge&logo=go&logoColor=white"></a>
  <a href="python"><img alt="Python" src="https://img.shields.io/badge/Python-0B4C69?style=for-the-badge&logo=python&logoColor=white"></a>
  <a href="go/internal/provider"><img alt="Terraform" src="https://img.shields.io/badge/Terraform-136F8C?style=for-the-badge&logo=terraform&logoColor=white"></a>
  <a href="deploy/k8s"><img alt="Kubernetes" src="https://img.shields.io/badge/Kubernetes-1B93A8?style=for-the-badge&logo=kubernetes&logoColor=white"></a>
  <a href="go/internal/store"><img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-0B4C69?style=for-the-badge&logo=postgresql&logoColor=white"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-A3125C?style=for-the-badge&labelColor=07324A"></a>
</p>

<h3 align="center"><a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/">Explore the live map</a></h3>

Most tools find sensitive data by its name or its shape. That works until someone renames it, scrambles it or mixes it into a sentence.

Blue Lagoon also reads the SQL that moves data around, so it can follow a customer's email into a table where nothing is called "email" anymore. It is named after the Blue Lagoon in Portland, Jamaica, which is much deeper than it looks.

## What the scan missed

<img src="docs/assets/trace.svg" width="100%" alt="The greeting column was built from last_name. The audience_key column goes back to customerEmail through contact_key.">

`greeting` holds text like "Hi Campbell". `audience_key` holds a scrambled code. The scan passes both as harmless. The knowledge graph traces them back to a name and an email address, two steps upstream.

Try it on the [live map](https://jamierowe15.github.io/blue-lagoon-metadata-lab/): select any column to see where it came from and what depends on it. The map is rebuilt from real results after every successful run.

<a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/"><img src="docs/assets/map.png" width="100%" alt="The live map, showing seven tables at three depths with the hidden columns traced to their origins"></a>

## What it does

<table>
<tr>
<td width="33%" valign="top"><img src="docs/assets/icon-scan.svg" width="44" alt=""><br><b>Scans</b><br>Reads PostgreSQL, SQLite and CSV, with connectors for Databricks and Azure. It samples values to classify them, then forgets them.</td>
<td width="33%" valign="top"><img src="docs/assets/icon-trace.svg" width="44" alt=""><br><b>Traces</b><br>Reads pipeline SQL to link each column to the ones it was built from, even across systems.</td>
<td width="33%" valign="top"><img src="docs/assets/icon-graph.svg" width="44" alt=""><br><b>Understands</b><br>An ontology knows that an email is a contact detail, and that a contact detail is personal information.</td>
</tr>
<tr>
<td valign="top"><img src="docs/assets/icon-onboard.svg" width="44" alt=""><br><b>Onboards</b><br>Data owners fill in a form. A custom Terraform provider does the rest, and repairs changes made by hand.</td>
<td valign="top"><img src="docs/assets/icon-access.svg" width="44" alt=""><br><b>Protects</b><br>No passwords to share. GitHub and Kubernetes prove who is calling with short-lived tokens.</td>
<td valign="top"><img src="docs/assets/icon-watch.svg" width="44" alt=""><br><b>Watches</b><br>Notices when a table changes, records who did what, and raises alerts that have tests of their own.</td>
</tr>
</table>

## How it fits together

<img src="docs/assets/architecture.svg" width="100%" alt="Owners describe a source, Terraform registers it with the catalogue API, and the scanner sends metadata there. Lineage comes from pipeline SQL. The knowledge graph is built from the catalogue. Every caller has a signed identity.">

| Folder | What is inside |
|---|---|
| [`onboarding/`](onboarding) | What data owners edit: sources, glossary, decisions, access rules |
| [`go/`](go) | Catalogue API, Go client, Terraform provider |
| [`python/`](python) | Scanner, connectors, SDK, lineage, knowledge graph |
| [`pipelines/`](pipelines) | The SQL that lineage is read from |
| [`deploy/`](deploy) | Containers, Kubernetes, Azure, alerts |
| [`scripts/`](scripts) | The end-to-end checks and the checklist |
| [`site/`](site) | The live map |

## Proof, not promises

Every push builds the whole platform on GitHub, attacks its sign-in, breaks things on purpose and records what happened. The checklist is made from those records, so an item only passes if its check really ran. Open the [latest run](https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml) and scroll down to read it.

| Check | What must happen |
|---|---|
| Forged and misdirected tokens | Refused |
| A source deleted by hand | Terraform notices and puts it back |
| 1,000 small sources, 10 of them broken | The other 990 are scanned and saved |
| Every copy of the API replaced on Kubernetes | No failed calls |
| Sampled values in the catalogue | None |

## Try it yourself

<details>
<summary><b>Add a data source with a form</b></summary>
<br>

Open an issue with the *Onboard a data source* form. A workflow checks it, explains anything that is wrong, and prepares a branch. When the pull request is merged, Terraform registers the source and the next scan reads it.
</details>

<details>
<summary><b>Use the Python SDK</b></summary>
<br>

```python
from lagoon.sdk import LagoonClient

for column in LagoonClient.from_env().columns(sensitivity="Restricted"):
    print(column["path"])
```
</details>

<details>
<summary><b>Run the whole platform</b></summary>
<br>

Fork the repo, go to Actions, choose *lab*, then *Run workflow*. Nothing needs to be installed.
</details>

<details>
<summary><b>Scan on-site and cloud data together</b></summary>
<br>

The hybrid run catalogues a database on a personal computer and a file in Azure Storage, and follows an email address from one to the other. See [how it works](docs/hybrid.md) and [the latest result](docs/hybrid-result.md).
</details>

<details>
<summary><b>Scan real cloud accounts</b></summary>
<br>

Azure and Databricks need an account, so they have their own workflows. Setup is in [docs/cloud.md](docs/cloud.md).
</details>

## Limits

- All data is invented, and classification is measured on a small set of columns. Real data would be messier.
- The scanner samples the first 50 rows, so it can miss rare values.
- The 1,000-source test uses tiny databases on one machine. It shows that failures are contained, not how fast large systems would be.
- Lineage reads `CREATE TABLE ... AS SELECT` only.
- The Collibra export follows the documented import layout, but has not been loaded into a real Collibra.

## Read more

[Design decisions](docs/decisions.md) explains each choice and what it costs. The [runbook](docs/runbook.md) covers what to do when something breaks. [Contributing](CONTRIBUTING.md) shows how to make a change.

Released under the [MIT license](LICENSE). Fonts used in the artwork are [credited here](docs/assets/CREDITS.md).
