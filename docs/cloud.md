# <a href="../README.md"><img src="assets/head-cloud.svg" width="40" align="center" alt="Front page"></a> Cloud setup

The main lab needs no accounts. These two extra workflows use real cloud services. The checklist shows them as "not run" until they succeed once.

## Azure

Creates a storage account, scans it with a read-only identity, proves that identity cannot write, and deletes everything. A run should cost very little, because the storage exists for a few minutes.

1. Open [Azure Cloud Shell](https://shell.azure.com) and choose Bash.
2. Run this, with your own repo name:

   ```bash
   curl -fsSLO https://raw.githubusercontent.com/jamierowe15/blue-lagoon-metadata-lab/main/deploy/azure/setup.sh
   bash setup.sh jamierowe15/blue-lagoon-metadata-lab
   ```

3. Add the five values it prints as repository **variables** in GitHub.
4. Go to Actions, choose *azure*, then *Run workflow*.

No password is created. Azure trusts tokens that GitHub signs for this repo's `main` branch.

To remove the setup: delete the resource group `rg-blue-lagoon-lab` and the app registrations `blue-lagoon-deploy` and `blue-lagoon-scan`.

## Databricks

Scans the sample tables in a Databricks workspace. The Free Edition is enough.

1. In Databricks, open **SQL Warehouses**, choose one, and copy its ID.
2. Create a personal access token in your user settings, with a short lifetime.
3. In GitHub, add the variables `DATABRICKS_HOST` (the full address, starting with `https://`) and `DATABRICKS_WAREHOUSE_ID`, and the **secret** `DATABRICKS_TOKEN`.
4. Go to Actions, choose *databricks*, then *Run workflow*.

---

[Front page](../README.md)

<!-- SPDX-License-Identifier: MIT -->
