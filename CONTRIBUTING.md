# <a href="README.md"><img src="docs/assets/head-contribute.svg" width="40" align="center" alt="Front page"></a> Contributing

Every change goes through a branch and a pull request, and the *lab* workflow must pass.

| Change | Edit | Extra rule |
|---|---|---|
| Add a source | `onboarding/sources/NAME.yaml`, or use the issue form | It needs an owner |
| Settle a column marked for review | `onboarding/decisions.yaml` | Someone else approves it, and it needs a `CHG-` number |
| Add a business term | `onboarding/glossary.yaml` | It needs a definition |
| Detect a new kind of data | `python/src/lagoon/rules.yaml` and `classify.py` | Add a test that passes and one that does not |
| Support a new kind of source | a new file in `python/src/lagoon/connectors/` | Add its settings to `onboard.py` and `go/internal/api/records.go` |
| Change who can do what | `onboarding/access.json` | Give the smallest role that works |

If a change adds a capability, add it to `capabilities.yaml` with the check that proves it.

<!-- SPDX-License-Identifier: MIT -->
