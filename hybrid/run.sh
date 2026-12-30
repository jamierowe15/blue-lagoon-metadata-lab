#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# The on-site half. Runs as root inside a temporary Linux that start.bat creates
# and later deletes. It must never be run in a Linux you want to keep.
set -euo pipefail
work=$PWD
test -f /etc/blue-lagoon-temporary || { echo "This is not the temporary Linux. Use start.bat."; exit 1; }
export LANG=C.UTF-8 LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive PIP_DISABLE_PIP_VERSION_CHECK=1

echo "Installing PostgreSQL, Go and Python in the temporary Linux. This takes a few minutes."
apt-get -qq update
apt-get -qq install -y --no-install-recommends \
  ca-certificates git golang-go openssl postgresql python3-venv >/tmp/install.log 2>&1 || {
  tail -20 /tmp/install.log; exit 1; }

echo "Building Blue Lagoon"
git clone -q --depth 1 https://github.com/jamierowe15/blue-lagoon-metadata-lab /opt/lagoon
cp -R "$work/files/." /opt/lagoon/
cd /opt/lagoon
python3 -m venv /opt/venv
# shellcheck source=/dev/null
. /opt/venv/bin/activate
pip install -q "./python[azure]"
GOTOOLCHAIN=auto go -C go build -o ../bin/ ./cmd/lagoon-api ./cmd/lagoon-dev-issuer

echo "Starting the on-site database"
service postgresql start >/dev/null
admin=$(openssl rand -hex 16)
READER_PASSWORD=$(openssl rand -hex 16)
runuser -u postgres -- psql -qc "ALTER USER postgres PASSWORD '$admin'" -c "CREATE DATABASE branch" -c "CREATE DATABASE lagoon"
export READER_PASSWORD
export ADMIN_DSN="postgresql://postgres:$admin@localhost/branch"
export PORTLAND_BRANCH_DSN="postgresql://branch_reader:$READER_PASSWORD@localhost/branch"
export LAGOON_DB_DSN="postgres://postgres:$admin@localhost/lagoon?sslmode=disable"
LAGOON_STORAGE_ACCOUNT=$(tr -d '\r\n ' < "$work/account.txt")
export LAGOON_STORAGE_ACCOUNT LAGOON_AZURE_PASS_FILE="$work/pass.txt"

echo "Scanning both sides"
python hybrid/run.py "$work/hybrid-result.md"
