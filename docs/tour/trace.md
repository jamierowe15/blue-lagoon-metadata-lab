<!-- SPDX-License-Identifier: MIT -->

<a href="../../python/src/lagoon/lineage.py"><img src="../assets/tile-trace.svg" width="176" alt="Read the lineage code"></a>

# Trace

Data gets copied. An email address becomes `contact_key` in one table and `audience_key` in the next, and neither looks like an email.

Blue Lagoon reads the SQL that built each table and links every column to the ones it came from, even when they live in another system.

## Open it

- [The pipelines it reads](../../pipelines)
- [Follow a column on the live map](https://jamierowe15.github.io/blue-lagoon-metadata-lab/)
- [One link per row: the tests](../../python/tests/test_meaning.py)

---

[Front page](../../README.md) · [Back: Scan](scan.md) · [Next: Understand](understand.md)
