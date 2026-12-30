<!-- SPDX-License-Identifier: MIT -->

<a href="../../go/internal/auth/auth.go"><img src="../assets/tile-sign-in.svg" width="176" alt="Read the sign-in code"></a>

# Sign in

There are no accounts and no shared passwords. GitHub or Kubernetes signs a token that lives for minutes, and the API checks who signed it, who it is for and whether it is still valid.

Each caller gets the smallest role that works. The scanner's own database login cannot change data.

## Open it

- [Who may do what](../../onboarding/access.json)
- [The attacks it must refuse](../../go/internal/auth/auth_test.go)
- [Why no passwords](../decisions.md#3-federated-identity-instead-of-passwords)

---

[Front page](../../README.md) · [Back: Onboard](onboard.md) · [Next: Watch](watch.md)
