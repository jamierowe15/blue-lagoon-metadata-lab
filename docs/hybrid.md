# <a href="../README.md"><img src="assets/head-hybrid.svg" width="40" align="center" alt="Front page"></a> Hybrid run

Many organizations keep some data in their own building and some in the cloud. This run shows Blue Lagoon working across both at once.

| Half | What it is |
|---|---|
| On site | A PostgreSQL database on a personal computer, closed to the network |
| Cloud | A file in Azure Storage |

One scanner reads both and writes to one catalogue. A pipeline then joins the Azure file to an on-site table, and lineage follows an email address from the cloud into a column called `follow_key`.

The latest result is in [hybrid-result.md](hybrid-result.md).

## Design choices

**The scanner sits on site and reaches out.** Nothing has to connect inward, so the database stays closed to the network. The cost is that the machine must be on when a scan is due.

**Azure gives a short pass, not a key.** The pass is signed with a Microsoft Entra identity, can only read, and stops working after two hours. The storage account has its shared keys turned off.

**Everything is temporary.** The script creates its own Linux and its own Azure resource group, and deletes both, even when a step fails.

**This never runs from GitHub.** Connecting a personal computer to a public repo would let strangers propose code that runs on it.

## Run it

You need Windows with WSL 2, the Azure CLI and an Azure account. Double-click `hybrid/start.bat`. It asks before it creates anything.

If the window is closed halfway, run it again. It removes what was left behind before it starts.

## Limits

This is one computer and one small file. It shows the pattern. It does not include a private network link such as a VPN or ExpressRoute, which a real organization would probably use.

---

[Front page](../README.md)

<!-- SPDX-License-Identifier: MIT -->
