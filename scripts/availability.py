# SPDX-License-Identifier: MIT
"""Call the API over and over, and count the calls that fail.

Runs inside the cluster while the API is being replaced.
"""
import ssl
import sys
import time
import urllib.request

seconds = int(sys.argv[1])
tls = ssl.create_default_context(cafile="/config/ca.crt")
calls = failures = 0
end = time.monotonic() + seconds
while time.monotonic() < end:
    calls += 1
    try:
        # A new connection each time, so every call can land on a different copy.
        with urllib.request.urlopen("https://lagoon-api:8443/readyz", context=tls, timeout=3) as reply:
            reply.read()
    except OSError as exc:
        failures += 1
        print("failed:", exc, file=sys.stderr)
    time.sleep(0.05)
print(calls, failures)
