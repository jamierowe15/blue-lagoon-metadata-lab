# SPDX-License-Identifier: MIT
# Short-lived Azure storage for the cloud scan. Created and deleted by each run.

terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.20"
    }
  }
}

provider "azurerm" {
  # The deploy identity only has rights inside one resource group.
  resource_provider_registrations = "none"
  storage_use_azuread             = true
  features {
    storage {
      data_plane_available = false
    }
  }
}

variable "suffix" {
  type        = string
  description = "Makes the storage account name unique, because names are shared worldwide."
}

variable "resource_group" {
  type = string
}

data "azurerm_resource_group" "lab" {
  name = var.resource_group
}

resource "azurerm_storage_account" "lab" {
  name                            = "lagoon${var.suffix}"
  resource_group_name             = data.azurerm_resource_group.lab.name
  location                        = data.azurerm_resource_group.lab.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false # no keys exist, so none can leak
  allow_nested_items_to_be_public = false
}

resource "azurerm_storage_container" "exports" {
  name               = "exports"
  storage_account_id = azurerm_storage_account.lab.id
}

resource "azurerm_storage_blob" "orders" {
  name                   = "orders.csv"
  storage_account_name   = azurerm_storage_account.lab.name
  storage_container_name = azurerm_storage_container.exports.name
  type                   = "Block"
  source                 = "${path.module}/../../samples/exports/orders.csv"
}

output "account" {
  value = azurerm_storage_account.lab.name
}
