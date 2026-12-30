// SPDX-License-Identifier: MIT

// Command terraform-provider-lagoon is started by Terraform, not by people.
package main

import (
	"context"
	"log"

	"github.com/hashicorp/terraform-plugin-framework/providerserver"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/provider"
)

func main() {
	err := providerserver.Serve(context.Background(), provider.New, providerserver.ServeOpts{
		Address: "registry.terraform.io/jamierowe15/lagoon",
	})
	if err != nil {
		log.Fatal(err)
	}
}
