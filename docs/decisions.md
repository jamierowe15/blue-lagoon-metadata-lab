# <a href="../README.md"><img src="assets/head-decisions.svg" width="40" align="center" alt="Front page"></a> Design decisions

Each one says what was chosen, why, and what it costs.

## 1. Score names and values together

Names mislead: `contact` holds emails, and `email_opt_in` holds 0 or 1. Values mislead too: a date could be a birthday or an opening date. So each gives points, and a column needs enough of them. Middle scores go to a person.

**Cost:** the points in `rules.yaml` need tuning, and someone has to review.

## 2. Never store sampled values

The catalogue would otherwise become a second copy of the most sensitive data. The scanner lists the fields it sends, and the API refuses any field it does not know. Either one alone would be enough.

**Cost:** a reviewer has to look at the source itself.

## 3. Federated identity instead of passwords

GitHub and Kubernetes already know which job is running and can sign a token that says so. The API checks that signature. There is no password to leak or rotate, and the audit trail names the job.

**Cost:** the API must check tokens correctly. That code is short, uses only Go's standard library, and most of its tests are attacks. A larger team should use a maintained library.

**Known gap:** Kubernetes signing keys are copied into the cluster's configuration at setup, so a key rotation needs a new setup.

## 4. A custom Terraform provider

A script could send YAML to the API. Terraform also shows a plan before anything changes, notices when someone changes a record by hand, and removes what was deleted from Git.

**Cost:** a provider is more code than a script, and Terraform needs somewhere to keep its state. This lab starts fresh each run, so it keeps none.

## 5. PostgreSQL holds the catalogue, and the graph is built from it

A graph database would answer graph questions directly, but would be one more system to run. The API needs transactions and safe updates, which PostgreSQL does well. The graph is rebuilt in seconds from the API when needed.

**Cost:** the graph is as old as its last build. With millions of columns, a graph database would be worth it.

## 6. Open standards for meaning

DCAT describes datasets, SKOS describes terms, PROV describes lineage and SHACL describes rules. Other tools already understand them.

**Cost:** more to learn than a private format.

## 7. Threads for scanning

Scanning is mostly waiting for databases, so threads are enough and simpler than separate machines. One failed source is recorded and the rest continue.

**Cost:** one machine is the limit. The next step would be a queue with several scanners, and scanning only what changed.

## 8. Masked views for analysts

Knowing where sensitive data is does not protect it. Views work in every PostgreSQL version without an extension, keep the same column names, and are easy to read before they are applied. Columns are listed one by one, so anything new stays closed until it is scanned.

**Cost:** an empty column cannot be used to join tables. Someone who needs that has to ask for access. The views also have to be written again after a table changes.

---

[Front page](../README.md)

<!-- SPDX-License-Identifier: MIT -->
