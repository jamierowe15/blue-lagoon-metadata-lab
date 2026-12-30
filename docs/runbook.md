# <a href="../README.md"><img src="assets/head-runbook.svg" width="40" align="center" alt="Front page"></a> Runbook

What to do when an alert fires. Each alert links to its section here.

## A source is not being scanned

1. Find the last scan: `kubectl -n lagoon get jobs`, then `kubectl -n lagoon logs job/NAME`.
2. The log gives the kind of error, for example `FAILED kingston-payments: OperationalError`. It hides the message, because database errors can contain passwords.
3. `OperationalError`: the database is down, or the reader's password changed.
4. `KeyError`: the environment variable named in the source file is not set.
5. `FileNotFoundError`: the location in the source file is wrong. Ask the owner to fix it.
6. Scan again: `kubectl -n lagoon create job retry --from=cronjob/lagoon-scan`.

## Many requests are refused

1. Read the reason in the API log: `kubectl -n lagoon logs -l app=lagoon-api | grep refused`.
2. `expired`: a client is not renewing its token.
3. `wrong audience`: a client asked for a token meant for another system.
4. `unknown key`: the identity provider changed its signing keys. In Kubernetes, run the setup again.
5. `role missing`: the caller is known but not allowed. Check `access.json` before changing anything.
6. `bad signature` from an unknown caller could be an attack. Tell security.

## The API returns errors

1. Check the database first: `kubectl -n lagoon get pods`. If `/readyz` fails, the API cannot reach it.
2. Look for `request failed` in the API log.
3. If it started after a release, go back: `kubectl -n lagoon rollout undo deployment/lagoon-api`.

## After an incident

Write down what happened, when it was noticed, the cause, and the check that would have caught it sooner. Then add that check.

---

[Front page](../README.md)

<!-- SPDX-License-Identifier: MIT -->
