<p align="center">
  <a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/"><img src="docs/assets/banner.svg" width="100%" alt="Blue Lagoon. Find the sensitive data that does not look sensitive. A line on a depth chart traces a column called audience_key back to customerEmail."></a>
</p>

<p align="center">
  <a href="https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml"><img alt="Lab status" src="https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml/badge.svg?branch=main"></a>
</p>

<p align="center">
  <a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/"><img alt="Explore the live map" src="docs/assets/button-map.svg" height="52"></a>
  <a href="docs/tour/scan.md"><img alt="Take the tour" src="docs/assets/button-tour.svg" height="52"></a>
  <a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/checklist.html"><img alt="See the checklist" src="docs/assets/button-checklist.svg" height="52"></a>
</p>

<p align="center">
  <a href="docs/built-with/go.md"><img alt="Go" src="docs/assets/pill-go.svg" height="36"></a>
  <a href="docs/built-with/python.md"><img alt="Python" src="docs/assets/pill-python.svg" height="36"></a>
  <a href="docs/built-with/terraform.md"><img alt="Terraform" src="docs/assets/pill-terraform.svg" height="36"></a>
  <a href="docs/built-with/kubernetes.md"><img alt="Kubernetes" src="docs/assets/pill-kubernetes.svg" height="36"></a>
  <a href="docs/built-with/postgresql.md"><img alt="PostgreSQL" src="docs/assets/pill-postgresql.svg" height="36"></a>
  <a href="LICENSE"><img alt="MIT license" src="docs/assets/pill-license.svg" height="36"></a>
</p>

Most tools find sensitive data by its name or its shape. That works until someone renames it, scrambles it or mixes it into a sentence.

Blue Lagoon also reads the SQL that moves data around, so it can follow a customer's email into a table where nothing is called "email" anymore. It is named after the Blue Lagoon in Portland, Jamaica, which is much deeper than it looks.

## <a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/"><img src="docs/assets/head-missed.svg" width="38" align="center" alt=""></a> What the scan missed

<img src="docs/assets/trace.svg" width="100%" alt="The greeting column was built from last_name. The audience_key column goes back to customerEmail through contact_key.">

`greeting` holds text like "Hi Campbell". `audience_key` holds a scrambled code. The scan passes both as harmless. The knowledge graph traces them back to a name and an email address, two steps upstream. Then it protects them: analysts get [views where those columns are empty](docs/tour/mask.md).

Try it on the [live map](https://jamierowe15.github.io/blue-lagoon-metadata-lab/): select any column to see where it came from and what depends on it. The map is rebuilt from real results after every successful run.

<a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/"><img src="docs/assets/map.png" width="100%" alt="The live map, showing seven tables at three depths with the hidden columns traced to their origins"></a>

## <a href="docs/tour/scan.md"><img src="docs/assets/head-does.svg" width="38" align="center" alt=""></a> What it does

<table>
<tr>
<td width="25%" align="center" valign="top"><a href="docs/tour/scan.md"><img src="docs/assets/tile-scan.svg" width="160" alt="Scan"></a><br>Reads databases, files and cloud storage. It samples values to classify them, then forgets them.</td>
<td width="25%" align="center" valign="top"><a href="docs/tour/trace.md"><img src="docs/assets/tile-trace.svg" width="160" alt="Trace"></a><br>Reads pipeline SQL to link each column to the ones it was built from.</td>
<td width="25%" align="center" valign="top"><a href="docs/tour/understand.md"><img src="docs/assets/tile-understand.svg" width="160" alt="Understand"></a><br>Knows that an email is a contact detail, and so personal information.</td>
<td width="25%" align="center" valign="top"><a href="docs/tour/mask.md"><img src="docs/assets/tile-mask.svg" width="160" alt="Mask"></a><br>Gives analysts views where every sensitive column is empty, even the hidden ones.</td>
</tr>
<tr>
<td width="25%" align="center" valign="top"><a href="docs/tour/onboard.md"><img src="docs/assets/tile-onboard.svg" width="160" alt="Onboard"></a><br>Data owners fill in a form. Terraform does the rest and repairs changes made by hand.</td>
<td width="25%" align="center" valign="top"><a href="docs/tour/sign-in.md"><img src="docs/assets/tile-sign-in.svg" width="160" alt="Sign in"></a><br>No passwords to share. GitHub and Kubernetes prove who is calling.</td>
<td width="25%" align="center" valign="top"><a href="docs/tour/watch.md"><img src="docs/assets/tile-watch.svg" width="160" alt="Watch"></a><br>Notices when a table changes and records who did what.</td>
<td width="25%" align="center" valign="top"><a href="docs/tour/prove.md"><img src="docs/assets/tile-prove.svg" width="160" alt="Prove"></a><br>Every push runs the whole platform and records what happened.</td>
</tr>
</table>

## <a href="docs/decisions.md"><img src="docs/assets/head-fits.svg" width="38" align="center" alt=""></a> How it fits together

<img src="docs/assets/architecture.svg" width="100%" alt="Owners describe a source, Terraform registers it with the catalogue API, and the scanner sends metadata there. Lineage comes from pipeline SQL. The knowledge graph is built from the catalogue, and masked views come from what it found. Every caller has a signed identity.">

| Folder | What is inside |
|---|---|
| [`onboarding/`](onboarding) | What data owners edit: sources, glossary, decisions, access rules |
| [`go/`](go) | Catalogue API, Go client, Terraform provider |
| [`python/`](python) | Scanner, connectors, SDK, lineage, knowledge graph |
| [`pipelines/`](pipelines) | The SQL that lineage is read from |
| [`deploy/`](deploy) | Containers, Kubernetes, Azure, alerts |
| [`scripts/`](scripts) | The end-to-end checks and the checklist |
| [`site/`](site) | The live map |

## <a href="https://jamierowe15.github.io/blue-lagoon-metadata-lab/checklist.html"><img src="docs/assets/head-prove.svg" width="38" align="center" alt=""></a> Proof, not promises

Every push builds the whole platform on GitHub, attacks its sign-in, breaks things on purpose and records what happened. The checklist is made from those records, so an item only passes if its check really ran. [Read the checklist from the latest run](https://jamierowe15.github.io/blue-lagoon-metadata-lab/checklist.html).

| Check | What must happen |
|---|---|
| Forged and misdirected tokens | Refused |
| A source deleted by hand | Terraform notices and puts it back |
| 1,000 small sources, 10 of them broken | The other 990 are scanned and saved |
| Every copy of the API replaced on Kubernetes | No failed calls |
| Sampled values in the catalogue | None |
| An analyst reads a hidden sensitive column | It is empty, and the table itself is closed |

## <a href="https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml"><img src="docs/assets/head-try.svg" width="38" align="center" alt=""></a> Try it yourself

<p align="center">
  <a href="https://github.com/jamierowe15/blue-lagoon-metadata-lab/issues/new?template=onboard.yml"><img alt="Add a data source with a form" src="docs/assets/try-form.svg" width="49%"></a>
  <a href="docs/try/sdk.md"><img alt="Use the Python SDK" src="docs/assets/try-sdk.svg" width="49%"></a>
  <a href="docs/try/platform.md"><img alt="Run the whole platform" src="docs/assets/try-platform.svg" width="49%"></a>
  <a href="docs/hybrid.md"><img alt="Scan on-site and cloud data together" src="docs/assets/try-hybrid.svg" width="49%"></a>
  <a href="docs/cloud.md"><img alt="Scan real cloud accounts" src="docs/assets/try-cloud.svg" width="49%"></a>
  <a href="docs/tour/mask.md"><img alt="See what analysts see" src="docs/assets/try-analyst.svg" width="49%"></a>
</p>

## <a href="docs/decisions.md"><img src="docs/assets/head-limits.svg" width="38" align="center" alt=""></a> Limits

- All data is invented, and classification is measured on a small set of columns. Real data would be messier.
- The scanner samples the first 50 rows, so it can miss rare values.
- The 1,000-source test uses tiny databases on one machine. It shows that failures are contained, not how fast large systems would be.
- Lineage reads `CREATE TABLE ... AS SELECT` only.
- Masked views are written for PostgreSQL sources, and a person applies them.
- The Collibra export follows the documented import layout, but has not been loaded into a real Collibra.

## <a href="docs/decisions.md"><img src="docs/assets/head-more.svg" width="38" align="center" alt=""></a> Read more

[Design decisions](docs/decisions.md) explains each choice and what it costs. The [runbook](docs/runbook.md) covers what to do when something breaks. [Contributing](CONTRIBUTING.md) shows how to make a change.

Released under the [MIT license](LICENSE). Fonts used in the artwork are [credited here](docs/assets/CREDITS.md).

<!-- SPDX-License-Identifier: MIT -->
