#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Install promtool, the Prometheus checker, and verify it is the real file.
set -euo pipefail
version=3.17.0
sha=9a73a05033c76ccec9dba2285eabdd897d347186908fa79417356f915fdb9427
file="prometheus-$version.linux-amd64.tar.gz"
curl -fsSL --retry 3 -o "/tmp/$file" "https://github.com/prometheus/prometheus/releases/download/v$version/$file"
echo "$sha  /tmp/$file" | sha256sum -c -
sudo tar xzf "/tmp/$file" -C /usr/local/bin --strip-components=1 "prometheus-$version.linux-amd64/promtool"
