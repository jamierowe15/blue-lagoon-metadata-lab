# SPDX-License-Identifier: MIT
# Onboarding as code: every file in sources/ becomes a source in the catalogue.
# Owners edit YAML. Terraform works out what to add, change or remove.

terraform {
  required_providers {
    lagoon = {
      source = "jamierowe15/lagoon"
    }
  }
}

provider "lagoon" {}

locals {
  sources = {
    for file in fileset(path.module, "sources/*.yaml") :
    trimsuffix(basename(file), ".yaml") => yamldecode(file("${path.module}/${file}"))
  }
  terms = { for term in yamldecode(file("${path.module}/glossary.yaml")) : term.name => term }
}

resource "lagoon_source" "all" {
  for_each    = local.sources
  name        = each.value.name
  owner       = each.value.owner
  domain      = each.value.domain
  type        = each.value.type
  description = try(each.value.description, null)
  settings    = each.value.settings
}

resource "lagoon_term" "all" {
  for_each   = local.terms
  name       = each.value.name
  definition = each.value.definition
  broader    = try(each.value.broader, null)
}

output "sources" {
  value = keys(lagoon_source.all)
}
