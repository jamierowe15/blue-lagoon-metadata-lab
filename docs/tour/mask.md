<!-- SPDX-License-Identifier: MIT -->

<a href="../../python/src/lagoon/protect.py"><img src="../assets/tile-mask.svg" width="176" alt="Read the masking code"></a>

# Mask

Finding sensitive data is half the job. `lagoon protect` turns the findings into PostgreSQL views, one per table, for people who analyse data but should not see personal details.

| Column in `campaign_audience` | What the scan said | What an analyst gets |
|---|---|---|
| `audience_key` | Harmless | Empty, because it was built from an email |
| `greeting` | Harmless | Empty, because it was built from a name |
| `spend` | Harmless | The real value |

- A column that still waits for a decision is empty until someone decides.
- A column added later is left out until the next scan.
- Analysts can read the views and not the tables behind them.

The command writes a script. A person reads it and applies it, because it changes who can see what.

```bash
lagoon graph                     # find the hidden columns first
lagoon protect --role analyst    # writes out/protect-SOURCE.sql
psql "$ADMIN_DSN" -f out/protect-kingston-payments.sql
```

In every run on GitHub, the script is applied and the data is then read the way an analyst would.

## Open it

- [See it on the live map](https://jamierowe15.github.io/blue-lagoon-metadata-lab/#masked)
- [The tests, including hostile column names](../../python/tests/test_protect.py)
- [Why views](../decisions.md#8-masked-views-for-analysts)

---

[Front page](../../README.md) · [Back: Understand](understand.md) · [Next: Onboard](onboard.md)
