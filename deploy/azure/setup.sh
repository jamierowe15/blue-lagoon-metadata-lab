#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run once in Azure Cloud Shell. It lets this GitHub repo sign in without a
# password, using two identities: one that builds and one that can only read.
set -euo pipefail
repo="${1:?Usage: bash setup.sh owner/repo}"
group=rg-blue-lagoon-lab
location=canadacentral

tenant=$(az account show --query tenantId -o tsv)
subscription=$(az account show --query id -o tsv)
az provider register --namespace Microsoft.Storage --wait
az group create --name "$group" --location "$location" -o none
scope="/subscriptions/$subscription/resourceGroups/$group"

# GitHub writes a repo's name in one of two ways, so trust both spellings.
info=$(curl -fsS "https://api.github.com/repos/$repo") || {
  echo "Could not read $repo. It must be public for this step." >&2; exit 1; }
owner_id=$(jq -r .owner.id <<<"$info")
repo_id=$(jq -r .id <<<"$info")
with_ids="${repo%/*}@$owner_id/${repo#*/}@$repo_id"

identity() { # name -> prints the client ID
  local app
  app=$(az ad app list --display-name "$1" --query "[0].appId" -o tsv)
  if [ -z "$app" ]; then app=$(az ad app create --display-name "$1" --query appId -o tsv); fi
  az ad sp show --id "$app" -o none 2>/dev/null || az ad sp create --id "$app" -o none
  local existing name subject
  existing=$(az ad app federated-credential list --id "$app" --query "[].name" -o tsv)
  for name in main main-ids; do
    subject="repo:$repo:ref:refs/heads/main"
    if [ "$name" = main-ids ]; then subject="repo:$with_ids:ref:refs/heads/main"; fi
    if ! grep -qx "$name" <<<"$existing"; then
      az ad app federated-credential create --id "$app" -o none --parameters "$(jq -n \
        --arg name "$name" --arg subject "$subject" '{name: $name, subject: $subject,
          issuer: "https://token.actions.githubusercontent.com", audiences: ["api://AzureADTokenExchange"]}')"
    fi
  done
  echo "$app"
}

grant() { # client ID, role
  local object
  object=$(az ad sp show --id "$1" --query id -o tsv)
  for _ in 1 2 3 4 5 6; do # a new identity takes a moment to appear everywhere
    if az role assignment create --assignee-object-id "$object" --assignee-principal-type ServicePrincipal \
      --role "$2" --scope "$scope" -o none; then return; fi
    sleep 10
  done
  return 1
}

deploy=$(identity blue-lagoon-deploy)
scan=$(identity blue-lagoon-scan)
grant "$deploy" "Contributor"
grant "$deploy" "Storage Blob Data Contributor"
grant "$scan" "Storage Blob Data Reader"

cat <<EOF

Done. In GitHub, open Settings > Secrets and variables > Actions > Variables
and add these five. They are names, not secrets.

AZURE_DEPLOY_CLIENT_ID  $deploy
AZURE_SCAN_CLIENT_ID    $scan
AZURE_TENANT_ID         $tenant
AZURE_SUBSCRIPTION_ID   $subscription
AZURE_RESOURCE_GROUP    $group
EOF
