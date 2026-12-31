<!-- SPDX-License-Identifier: MIT -->

<a href="../../onboarding/main.tf"><img src="../assets/hero-terraform.svg" width="100%" alt="Open the code"></a>

# Terraform

Terraform usually creates servers. Here a custom provider, written in Go for this project, uses it to register data sources and business terms.

```mermaid
flowchart LR
  A["Owner writes a short file"] --> B["Terraform shows a plan"]
  B --> C["Source is registered"]
  C --> D["Someone deletes it by hand"]
  D --> E["Terraform notices"]
  E --> C
  classDef a fill:#f5dd9c,stroke:#c99d3f,color:#533903
  classDef b fill:#c0b8f4,stroke:#7066c6,color:#281e66
  classDef c fill:#9ddcbd,stroke:#3f9c74,color:#0b412b
  classDef d fill:#f8b0a0,stroke:#cd6650,color:#5b1c10
  class A a
  class B,E b
  class C c
  class D d
```

Every run on GitHub does exactly this: it registers the sources, deletes one by hand, and checks that Terraform puts it back.

Terraform also describes the Azure storage used by the optional cloud run.

## Open it

- [The provider](../../go/internal/provider/provider.go)
- [What owners write](../../onboarding/sources/kingston-payments.yaml)
- [The Azure storage](../../deploy/azure/main.tf)
- [Why a provider and not a script](../decisions.md#4-a-custom-terraform-provider)

---

[Front page](../../README.md) · [Back: Python](python.md) · [Next: Kubernetes](kubernetes.md)
