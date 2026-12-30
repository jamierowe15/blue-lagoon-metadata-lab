// SPDX-License-Identifier: MIT

// Package provider is a custom Terraform provider for the catalogue API.
package provider

import (
	"context"
	"os"

	"github.com/hashicorp/terraform-plugin-framework/datasource"
	"github.com/hashicorp/terraform-plugin-framework/provider"
	"github.com/hashicorp/terraform-plugin-framework/provider/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/client"
)

type lagoon struct{}

type config struct {
	URL    types.String `tfsdk:"url"`
	Token  types.String `tfsdk:"token"`
	CAFile types.String `tfsdk:"ca_file"`
}

// New returns the provider.
func New() provider.Provider { return &lagoon{} }

func (*lagoon) Metadata(_ context.Context, _ provider.MetadataRequest, r *provider.MetadataResponse) {
	r.TypeName = "lagoon"
}

func (*lagoon) Schema(_ context.Context, _ provider.SchemaRequest, r *provider.SchemaResponse) {
	r.Schema = schema.Schema{
		Description: "Onboards data sources and glossary terms to the Blue Lagoon catalogue.",
		Attributes: map[string]schema.Attribute{
			"url":     schema.StringAttribute{Optional: true, Description: "API address. Defaults to LAGOON_URL."},
			"token":   schema.StringAttribute{Optional: true, Sensitive: true, Description: "Sign-in token. Defaults to LAGOON_TOKEN."},
			"ca_file": schema.StringAttribute{Optional: true, Description: "Certificate authority to trust. Defaults to LAGOON_CA_FILE."},
		},
	}
}

func (*lagoon) Configure(ctx context.Context, q provider.ConfigureRequest, r *provider.ConfigureResponse) {
	var c config
	r.Diagnostics.Append(q.Config.Get(ctx, &c)...)
	if r.Diagnostics.HasError() {
		return
	}
	address := first(c.URL, "LAGOON_URL")
	token := first(c.Token, "LAGOON_TOKEN")
	if address == "" || token == "" {
		r.Diagnostics.AddError("The provider needs an address and a token", "Set LAGOON_URL and LAGOON_TOKEN.")
		return
	}
	api, err := client.New(address, token, first(c.CAFile, "LAGOON_CA_FILE"))
	if err != nil {
		r.Diagnostics.AddError("Could not set up the API client", err.Error())
		return
	}
	r.ResourceData = api
}

func first(value types.String, variable string) string {
	if v := value.ValueString(); v != "" {
		return v
	}
	return os.Getenv(variable)
}

func (*lagoon) Resources(context.Context) []func() resource.Resource {
	return []func() resource.Resource{
		func() resource.Resource { return &sourceResource{} },
		func() resource.Resource { return &termResource{} },
	}
}

func (*lagoon) DataSources(context.Context) []func() datasource.DataSource { return nil }
