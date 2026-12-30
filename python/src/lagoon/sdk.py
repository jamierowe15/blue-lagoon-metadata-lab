# SPDX-License-Identifier: MIT
"""Python SDK for the catalogue API. It uses only the standard library.

    from lagoon.sdk import LagoonClient
    client = LagoonClient.from_env()
    for column in client.columns(sensitivity="Restricted"):
        print(column["path"])
"""
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

AUDIENCE = "blue-lagoon"


class LagoonError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status = status


def github_token(audience: str = AUDIENCE) -> str:
    """Ask GitHub Actions for a short-lived token that proves which job this is."""
    url = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + urllib.parse.quote(audience)
    request = urllib.request.Request(
        url, headers={"Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)["value"]


def find_token() -> str:
    """Kubernetes gives a file, a person gives a value, GitHub Actions gives a service to ask."""
    if path := os.environ.get("LAGOON_TOKEN_FILE"):
        return Path(path).read_text(encoding="utf-8").strip()
    if token := os.environ.get("LAGOON_TOKEN"):
        return token
    return github_token()


class LagoonClient:
    RETRIES = 4
    TOKEN_SECONDS = 60  # refresh well before the token's five minutes run out

    def __init__(self, url: str, token: Callable[[], str] = find_token, ca_file: str | None = None):
        self.url = url.rstrip("/")
        self._get_token = token
        self._token, self._token_at = "", float("-inf")
        self._lock = threading.Lock()
        self._tls = ssl.create_default_context(cafile=ca_file)

    @classmethod
    def from_env(cls) -> "LagoonClient":
        return cls(os.environ["LAGOON_URL"], ca_file=os.environ.get("LAGOON_CA_FILE"))

    # Records: kind is "sources", "terms", "catalogs" or "lineage".

    def put(self, kind: str, name: str, body: dict, version: int | None = None) -> int:
        """Save a record. With a version, refuse if someone else changed it first."""
        headers = {"If-Match": f'"{version}"'} if version else {}
        return self._call("PUT", self._path(kind, name), body, headers)["version"]

    def get(self, kind: str, name: str) -> dict:
        return self._call("GET", self._path(kind, name))

    def delete(self, kind: str, name: str) -> None:
        self._call("DELETE", self._path(kind, name))

    def records(self, kind: str) -> Iterator[dict]:
        return self._pages(f"/v1/{kind}", {})

    def columns(self, **filters: str) -> Iterator[dict]:
        """Search columns by q, label, sensitivity or status."""
        return self._pages("/v1/columns", filters)

    def changes(self) -> list[dict]:
        return self._call("GET", "/v1/changes")["items"]

    def audit(self) -> list[dict]:
        return self._call("GET", "/v1/audit")["items"]

    @staticmethod
    def _path(kind: str, name: str) -> str:
        return f"/v1/{kind}/{urllib.parse.quote(name, safe='')}"

    def _pages(self, path: str, query: dict) -> Iterator[dict]:
        after = ""
        while True:
            page = self._call("GET", path + "?" + urllib.parse.urlencode({**query, "after": after, "limit": 500}))
            yield from page["items"]
            after = page["next"]
            if not after:
                return

    def _bearer(self) -> str:
        with self._lock:
            if time.monotonic() - self._token_at > self.TOKEN_SECONDS:
                self._token, self._token_at = self._get_token(), time.monotonic()
            return self._token

    def _call(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(self.RETRIES):
            request = urllib.request.Request(self.url + path, method=method, data=data, headers={
                "Authorization": f"Bearer {self._bearer()}", "Content-Type": "application/json", **(headers or {})})
            try:
                with urllib.request.urlopen(request, timeout=30, context=self._tls) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                text = exc.read().decode(errors="replace").strip()
                # A 4xx is our mistake, so trying again would not help.
                if exc.code < 500 or attempt == self.RETRIES - 1:
                    raise LagoonError(exc.code, text) from None
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                if attempt == self.RETRIES - 1:
                    raise
            time.sleep(0.25 * 2**attempt)
        raise AssertionError("unreachable")
