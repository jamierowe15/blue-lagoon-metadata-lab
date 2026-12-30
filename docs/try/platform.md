# <a href="../../README.md"><img src="../assets/head-try.svg" width="40" align="center" alt="Front page"></a> Run the whole platform

It runs on GitHub's computers. Nothing needs to be installed.

1. [Fork this repo](https://github.com/jamierowe15/blue-lagoon-metadata-lab/fork).
2. In your copy, open **Actions** and turn workflows on.
3. Choose **lab**, then **Run workflow**.

After about four minutes, open the run and scroll down to read its checklist.

| Job | What it does |
|---|---|
| Tests and code checks | Python, Go, alert and Azure configuration tests |
| Whole platform, end to end | Starts the API, onboards three sources, scans, traces, masks, then tries to break it |
| Kubernetes | Builds the containers and replaces every copy of the API while it answers calls |
| Checklist | Turns the recorded evidence into the list |

To publish your own live map, add a repository variable named `LIVE_MAP` with the value `true`, and set **Pages** to publish from GitHub Actions.

## Open it

- [The runs of this repo](https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml)
- [The workflow](../../.github/workflows/lab.yml)
- [The end-to-end checks](../../scripts/e2e.py)

---

[Front page](../../README.md) · [Back: Use the Python SDK](sdk.md)

<!-- SPDX-License-Identifier: MIT -->
