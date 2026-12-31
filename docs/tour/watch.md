<!-- SPDX-License-Identifier: MIT -->

<a href="../runbook.md"><img src="../assets/tile-watch.svg" width="176" alt="What to do when an alert fires"></a>

# Watch

Every scan is compared with the last one. A new column, a changed type or a different label is recorded, and every change to the catalogue names who made it.

Alerts fire when a source stops being scanned, when many requests are refused, or when the API fails. The alerts have tests of their own.

## Open it

- [What to do when one fires](../runbook.md)
- [The alert tests](../../deploy/monitoring/alerts_test.yml)
- [How changes are found](../../go/internal/api/records.go)

---

[Front page](../../README.md) · [Back: Sign in](sign-in.md) · [Next: Prove](prove.md)
