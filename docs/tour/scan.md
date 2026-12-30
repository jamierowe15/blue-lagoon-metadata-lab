<!-- SPDX-License-Identifier: MIT -->

<a href="../../python/src/lagoon/classify.py"><img src="../assets/tile-scan.svg" width="176" alt="Read the classifier"></a>

# Scan

The scanner reads table structure and up to 50 rows from each table. Every column gets points for its name and for how many sampled values pass a test, such as the check digit on a payment card. Enough points and it is labelled. Not quite enough and a person decides.

The samples are then dropped. The scanner sends names, types and labels only, and the API refuses any field it does not know.

## Open it

- [The points, in one file](../../python/src/lagoon/rules.yaml)
- [The connectors](../../python/src/lagoon/connectors)
- [Why names and values are scored together](../decisions.md#1-score-names-and-values-together)

---

[Front page](../../README.md) · [Next: Trace](trace.md)
