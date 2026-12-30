# SPDX-License-Identifier: MIT
"""Run the platform on Kubernetes and check it from the inside.

Needs kubectl pointed at a test cluster that already holds both lab images.
"""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from evidence import record

ROOT = Path(__file__).parents[1]
MANIFESTS = ROOT / "deploy" / "k8s"
results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(record(name, bool(ok), detail))


def kubectl(*args: str, stdin: str | None = None, ok: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(["kubectl", "-n", "lagoon", *args], input=stdin, capture_output=True, text=True)
    if ok and done.returncode:
        raise SystemExit(f"kubectl {' '.join(args[:3])}: {done.stderr}")
    return done


def apply(name: str) -> None:
    kubectl("apply", "-f", str(MANIFESTS / name))


def apply_generated(*create: str) -> None:
    """Create or update an object without printing what is inside it."""
    kubectl("apply", "-f", "-", stdin=kubectl("create", *create, "--dry-run=client", "-o", "yaml").stdout)


@contextmanager
def forward(target: str, local: int, remote: int):
    process = subprocess.Popen(["kubectl", "-n", "lagoon", "port-forward", target, f"{local}:{remote}"],
                               stdout=subprocess.PIPE, text=True)
    try:
        process.stdout.readline()  # printed once the tunnel is ready
        yield
    finally:
        process.terminate()
        process.wait()


def prepare(work: Path) -> dict[str, str]:
    subprocess.run(["bash", str(ROOT / "scripts" / "certs.sh"), str(work)], check=True)
    admin, reader = secrets.token_hex(16), secrets.token_hex(16)
    issuer = json.loads(kubectl("get", "--raw", "/.well-known/openid-configuration").stdout)["issuer"]
    (work / "jwks.json").write_text(kubectl("get", "--raw", "/openid/v1/jwks").stdout)

    # Start clean, because each run makes new passwords.
    kubectl("delete", "namespace", "lagoon", "--ignore-not-found", "--timeout=120s")
    kubectl("apply", "-f", "-", stdin="apiVersion: v1\nkind: Namespace\nmetadata:\n  name: lagoon\n"
            "  labels:\n    pod-security.kubernetes.io/warn: restricted\n")
    apply_generated("secret", "generic", "lagoon-secrets", f"--from-literal=admin-password={admin}",
                    f"--from-literal=api-dsn=postgres://postgres:{admin}@postgres:5432/postgres?sslmode=disable",
                    f"--from-literal=reader-dsn=postgresql://metadata_reader:{reader}@postgres:5432/postgres")
    apply_generated("secret", "tls", "lagoon-tls", f"--cert={work / 'tls.crt'}", f"--key={work / 'tls.key'}")
    apply_generated("configmap", "lagoon-config", f"--from-literal=issuer={issuer}",
                    f"--from-file=ca.crt={work / 'ca.crt'}", f"--from-file=jwks.json={work / 'jwks.json'}",
                    f"--from-file=access.json={MANIFESTS / 'access.json'}")
    return {"admin": admin, "reader": reader}


def python(*args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=ROOT, env={**os.environ, **env},
                          capture_output=True, text=True)


def token(account: str) -> str:
    return kubectl("create", "token", account, "--audience=blue-lagoon", "--duration=10m").stdout.strip()


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        passwords = prepare(work)
        for name in ("network.yaml", "database.yaml", "scanner.yaml", "api.yaml", "probes.yaml"):
            apply(name)
        kubectl("rollout", "status", "deployment/postgres", "--timeout=180s")
        kubectl("rollout", "status", "deployment/lagoon-api", "--timeout=180s")
        kubectl("wait", "--for=condition=Ready", "pod/probe", "pod/stranger", "--timeout=120s")
        check("k8s-running", True, "2 API copies, a database and a scheduled scanner")

        with forward("deployment/postgres", 15432, 5432):
            done = python("scripts/seed.py", READER_PASSWORD=passwords["reader"],
                          ADMIN_DSN=f"postgresql://postgres:{passwords['admin']}@localhost:15432/postgres")
            if done.returncode:
                raise SystemExit(done.stderr)

        api = {"LAGOON_URL": "https://localhost:18443", "LAGOON_CA_FILE": str(work / "ca.crt")}
        source = "onboarding/sources/kingston-payments.yaml"
        # A refused call can cut the tunnel, so each call gets its own.
        with forward("service/lagoon-api", 18443, 8443):
            refused = python("-m", "lagoon.cli", "register", source, **api, LAGOON_TOKEN=token("lagoon-scanner"))
        with forward("service/lagoon-api", 18443, 8443):
            allowed = python("-m", "lagoon.cli", "register", source, **api, LAGOON_TOKEN=token("lagoon-steward"))
        check("k8s-roles", "403" in refused.stderr and allowed.returncode == 0,
              "the scanner cannot onboard sources, the steward can")
        if not results[-1]:
            print(refused.stderr, allowed.stderr)

        kubectl("delete", "job", "scan-now", "--ignore-not-found")
        kubectl("create", "job", "scan-now", "--from=cronjob/lagoon-scan")
        finished = kubectl("wait", "--for=condition=Complete", "job/scan-now", "--timeout=180s", ok=False)
        log = kubectl("logs", "job/scan-now", ok=False).stdout.strip()
        check("k8s-scan", finished.returncode == 0 and "scanned kingston-payments" in log,
              "signed in with its Kubernetes identity")
        if not results[-1]:
            print(kubectl("describe", "pods", "-l", "app=lagoon-scanner", ok=False).stdout, log)

        connect = "import socket; socket.create_connection(('{}', {}), 4)"
        reached = kubectl("exec", "probe", "--", "python", "-c", connect.format("lagoon-api", 8443), ok=False)
        blocked = [kubectl("exec", pod, "--", "python", "-c", connect.format(host, port), ok=False).returncode != 0
                   for pod, host, port in (("stranger", "lagoon-api", 8443), ("stranger", "postgres", 5432),
                                           ("probe", "postgres", 5432))]
        check("k8s-network", reached.returncode == 0 and all(blocked),
              f"{sum(blocked)} of 3 forbidden paths are blocked")

        script = (ROOT / "scripts" / "availability.py").read_text()
        load = subprocess.Popen(["kubectl", "-n", "lagoon", "exec", "probe", "--", "python", "-c", script, "45"],
                                stdout=subprocess.PIPE, text=True)
        time.sleep(3)
        kubectl("rollout", "restart", "deployment/lagoon-api")
        kubectl("rollout", "status", "deployment/lagoon-api", "--timeout=120s")
        answer = load.communicate()[0].split()
        calls, failures = (int(n) for n in answer) if len(answer) == 2 else (0, 1)
        check("k8s-zero-downtime", calls > 100 and failures == 0,
              f"{calls} calls during a full replacement, {failures} failed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
