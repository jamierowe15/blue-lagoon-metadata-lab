#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Make a private certificate authority and a server certificate for one run.
set -euo pipefail
cd "$1"
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -keyout ca.key -out ca.crt \
  -subj "/CN=Blue Lagoon Lab CA" -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
openssl req -newkey rsa:2048 -nodes -keyout tls.key -out tls.csr -subj "/CN=lagoon-api" 2>/dev/null
cat > tls.ext <<EOF
basicConstraints=CA:FALSE
subjectAltName=DNS:localhost,DNS:lagoon-api,DNS:lagoon-api.lagoon.svc
authorityKeyIdentifier=keyid
extendedKeyUsage=serverAuth
EOF
openssl x509 -req -in tls.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 2 \
  -extfile tls.ext -out tls.crt 2>/dev/null
rm ca.key tls.csr tls.ext
