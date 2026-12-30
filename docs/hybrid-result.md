# <a href="../README.md"><img src="assets/head-hybrid.svg" width="40" align="center" alt="Front page"></a> Hybrid run

Run on 2026-12-23, on a personal computer, with real Azure Storage. Unlike the main checklist, this one is not run by GitHub, because half of it is not in the cloud. All data is invented.

| Check | Result | Detail |
|---|---|---|
| The on-site database is closed to the network | PASS | It only answers on localhost |
| The scanner cannot change on-site data | PASS | Its login may only read |
| The scanner cannot change data in Azure | PASS | Its pass may only read, and expires in two hours |
| One catalogue holds both sides | PASS | 10 columns, on site and in Azure |
| Sensitive data was found on both sides | PASS | 4 columns were labelled |
| Lineage crosses from Azure to the on-site database | PASS | follow_key looks harmless, but it was built from an email address stored in Azure |
| A change in Azure shows what it affects on site | PASS | 1 on-site column |
| The catalogue holds no raw data | PASS | Only names, types and labels were saved |

How it works: [hybrid.md](hybrid.md)

---

[Front page](../README.md)

<!-- SPDX-License-Identifier: MIT -->
