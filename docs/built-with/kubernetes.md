<!-- SPDX-License-Identifier: MIT -->

<a href="../../deploy/k8s/api.yaml"><img src="../assets/hero-kubernetes.svg" width="100%" alt="Open the code"></a>

# Kubernetes

Every run on GitHub starts a real cluster, installs the platform and tests it from the inside.

```mermaid
flowchart LR
  S["Scanner, every hour"] -->|signed token| A["API, 2 copies"]
  P["Test pod"] --> A
  A --> D[("PostgreSQL")]
  S -->|read only| D
  X["Stranger pod"] -. blocked .-> A
  X -. blocked .-> D
  P -. blocked .-> D
  classDef a fill:#9cc9f5,stroke:#3f7dc2,color:#0c2f5c
  classDef s fill:#8adbe2,stroke:#2590a2,color:#063f4a
  classDef d fill:#9ddcbd,stroke:#3f9c74,color:#0b412b
  classDef x fill:#f8b0a0,stroke:#cd6650,color:#5b1c10
  class A a
  class S,P s
  class D d
  class X x
```

| Test | What must happen |
|---|---|
| Replace every copy of the API while it is being called | No call fails |
| Try three paths that are not allowed | All three are blocked |
| Scanner tries to add a source | Refused, its role only allows scanning |
| Scanner signs in | It uses its Kubernetes identity, with no stored API password |

**The API container is almost empty.** It has no shell and no package manager, it does not run as an administrator, and it cannot write to its own disk.

## Open it

- [The API](../../deploy/k8s/api.yaml)
- [The hourly scan](../../deploy/k8s/scanner.yaml)
- [Who may talk to whom](../../deploy/k8s/network.yaml)
- [The tests](../../scripts/k8s.py)
- [See it run](https://github.com/jamierowe15/blue-lagoon-metadata-lab/actions/workflows/lab.yml)

---

[Front page](../../README.md) · [Back: Terraform](terraform.md) · [Next: PostgreSQL](postgresql.md)
