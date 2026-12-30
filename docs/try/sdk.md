# <a href="../../README.md"><img src="../assets/head-sdk.svg" width="40" align="center" alt="Front page"></a> Use the Python SDK

List every restricted column, whatever it is called:

```python
from lagoon.sdk import LagoonClient

for column in LagoonClient.from_env().columns(sensitivity="Restricted"):
    print(column["path"])
```

The client pages through long results, retries when the server is busy, and renews its sign-in token.

| Setting | What it is |
|---|---|
| `LAGOON_URL` | The address of the catalogue API |
| `LAGOON_CA_FILE` | The certificate to trust, if it is a private one |
| `LAGOON_TOKEN` or `LAGOON_TOKEN_FILE` | A token. Not needed inside GitHub Actions |

## More things to ask

```python
client = LagoonClient.from_env()
client.columns(q="email")            # search by name
client.columns(status="review")      # what still waits for a person
client.changes()                     # what changed between scans
client.audit()                       # who did what
```

## Open it

- [The SDK, in one file](../../python/src/lagoon/sdk.py)
- [Its tests](../../python/tests/test_sdk.py)
- [The API it talks to](../../go/internal/api/openapi.yaml)

---

[Front page](../../README.md) · [Next: Run the whole platform](platform.md)

<!-- SPDX-License-Identifier: MIT -->
