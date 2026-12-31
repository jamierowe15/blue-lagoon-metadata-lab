<!-- SPDX-License-Identifier: MIT -->

<a href="../../python/src/lagoon/scan.py"><img src="../assets/hero-python.svg" width="100%" alt="Open the code"></a>

# Python

The scanner looks at many sources at once. If one is broken, it is reported and the others carry on.

| Command | What it does |
|---|---|
| `lagoon validate` | Checks the files that data owners write |
| `lagoon scan` | Reads each source and labels its columns |
| `lagoon lineage` | Reads the pipeline SQL and links columns |
| `lagoon graph` | Builds the knowledge graph and finds hidden sensitive columns |
| `lagoon protect` | Writes the masked views |
| `lagoon export` | Writes the catalogue in Collibra's import layout |

**Adding a new kind of source** takes one function that returns tables and columns.

## Open it

- [The classifier](../../python/src/lagoon/classify.py)
- [Use the SDK](../try/sdk.md)
- [The tests](../../python/tests)
- [Browse the Python code](../../python)

---

[Front page](../../README.md) · [Back: Go](go.md) · [Next: Terraform](terraform.md)
