<!-- SPDX-License-Identifier: MIT -->

<a href="../../go/cmd/lagoon-api/main.go"><img src="../assets/hero-go.svg" width="100%" alt="Open the code"></a>

# Go

The catalogue API is one small program with no web framework. Any number of copies can run at once, because everything they share is in PostgreSQL.

| Part | What it does |
|---|---|
| [API](../../go/internal/api/server.go) | Saves and serves sources, terms, scans and lineage, one page at a time |
| [Sign-in](../../go/internal/auth/auth.go) | Checks signed tokens from GitHub and Kubernetes |
| [Record rules](../../go/internal/api/records.go) | Refuses unknown fields, so sampled values can never be saved |
| [Metrics](../../go/internal/api/metrics.go) | Counts requests, refusals and the age of each scan |
| [Client](../../go/client/client.go) | Used by the Terraform provider |

**Two people cannot overwrite each other.** Every record has a version. A change that names an old version is refused.

## Open it

- [The attacks sign-in must refuse](../../go/internal/auth/auth_test.go)
- [The API description](../../go/internal/api/openapi.yaml)
- [Browse the Go code](../../go)

---

[Front page](../../README.md) · [Next: Python](python.md)
