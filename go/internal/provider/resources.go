// SPDX-License-Identifier: MIT

package provider

import (
	"context"
	"errors"
	"fmt"
	"regexp"

	"github.com/hashicorp/terraform-plugin-framework/diag"
	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/planmodifier"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/stringplanmodifier"
	"github.com/hashicorp/terraform-plugin-framework/schema/validator"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/client"
)

// pattern checks text while planning, before anything is sent to the API.
type pattern struct {
	expression *regexp.Regexp
	message    string
}

func (p pattern) Description(context.Context) string         { return p.message }
func (p pattern) MarkdownDescription(context.Context) string { return p.message }
func (p pattern) ValidateString(_ context.Context, q validator.StringRequest, r *validator.StringResponse) {
	if q.ConfigValue.IsNull() || q.ConfigValue.IsUnknown() {
		return
	}
	if !p.expression.MatchString(q.ConfigValue.ValueString()) {
		r.Diagnostics.AddAttributeError(q.Path, "Invalid value", p.message)
	}
}

// A record's name is its identity, so a new name means a new record.
var fixedName = []planmodifier.String{stringplanmodifier.RequiresReplace()}

// base holds the API client that both resources share.
type base struct{ api *client.Client }

func (b *base) Configure(_ context.Context, q resource.ConfigureRequest, r *resource.ConfigureResponse) {
	if q.ProviderData == nil {
		return
	}
	api, ok := q.ProviderData.(*client.Client)
	if !ok {
		r.Diagnostics.AddError("Unexpected provider data", fmt.Sprintf("%T", q.ProviderData))
		return
	}
	b.api = api
}

func (b *base) ImportState(ctx context.Context, q resource.ImportStateRequest, r *resource.ImportStateResponse) {
	resource.ImportStatePassthroughID(ctx, path.Root("name"), q, r)
}

func (b *base) save(ctx context.Context, kind, name string, body any, diags *diag.Diagnostics) {
	if diags.HasError() {
		return
	}
	if err := b.api.Put(ctx, kind, name, body); err != nil {
		diags.AddError("Could not save "+name, err.Error())
	}
}

func (b *base) remove(ctx context.Context, kind, name string, diags *diag.Diagnostics) {
	if diags.HasError() {
		return
	}
	if err := b.api.Delete(ctx, kind, name); err != nil {
		diags.AddError("Could not delete "+name, err.Error())
	}
}

// optional keeps "not set" and "" apart, or Terraform reports false changes.
func optional(value string) types.String {
	if value == "" {
		return types.StringNull()
	}
	return types.StringValue(value)
}

// ---- lagoon_source ----

type sourceResource struct{ base }

type sourceModel struct {
	Name        types.String      `tfsdk:"name"`
	Owner       types.String      `tfsdk:"owner"`
	Domain      types.String      `tfsdk:"domain"`
	Type        types.String      `tfsdk:"type"`
	Description types.String      `tfsdk:"description"`
	Settings    map[string]string `tfsdk:"settings"`
}

func (*sourceResource) Metadata(_ context.Context, _ resource.MetadataRequest, r *resource.MetadataResponse) {
	r.TypeName = "lagoon_source"
}

func (*sourceResource) Schema(_ context.Context, _ resource.SchemaRequest, r *resource.SchemaResponse) {
	r.Schema = schema.Schema{
		Description: "A data source that the scanner reads.",
		Attributes: map[string]schema.Attribute{
			"name": schema.StringAttribute{Required: true, PlanModifiers: fixedName, Validators: []validator.String{
				pattern{regexp.MustCompile(`^[a-z][a-z0-9-]{1,62}$`), "use lowercase letters, digits and dashes"}}},
			"owner": schema.StringAttribute{Required: true, Validators: []validator.String{
				pattern{regexp.MustCompile(`^[^@\s]+@[^@\s]+\.[^@\s]+$`), "use the owner's email address"}}},
			"domain":      schema.StringAttribute{Required: true},
			"type":        schema.StringAttribute{Required: true},
			"description": schema.StringAttribute{Optional: true},
			"settings":    schema.MapAttribute{Required: true, ElementType: types.StringType},
		},
	}
}

func (m sourceModel) body() client.Source {
	return client.Source{Name: m.Name.ValueString(), Owner: m.Owner.ValueString(), Domain: m.Domain.ValueString(),
		Type: m.Type.ValueString(), Description: m.Description.ValueString(), Settings: m.Settings}
}

func (s *sourceResource) Create(ctx context.Context, q resource.CreateRequest, r *resource.CreateResponse) {
	var m sourceModel
	r.Diagnostics.Append(q.Plan.Get(ctx, &m)...)
	s.save(ctx, "sources", m.Name.ValueString(), m.body(), &r.Diagnostics)
	if !r.Diagnostics.HasError() {
		r.Diagnostics.Append(r.State.Set(ctx, m)...)
	}
}

func (s *sourceResource) Update(ctx context.Context, q resource.UpdateRequest, r *resource.UpdateResponse) {
	var m sourceModel
	r.Diagnostics.Append(q.Plan.Get(ctx, &m)...)
	s.save(ctx, "sources", m.Name.ValueString(), m.body(), &r.Diagnostics)
	if !r.Diagnostics.HasError() {
		r.Diagnostics.Append(r.State.Set(ctx, m)...)
	}
}

func (s *sourceResource) Read(ctx context.Context, q resource.ReadRequest, r *resource.ReadResponse) {
	var name types.String
	r.Diagnostics.Append(q.State.GetAttribute(ctx, path.Root("name"), &name)...)
	if r.Diagnostics.HasError() {
		return
	}
	var found client.Source
	err := s.api.Get(ctx, "sources", name.ValueString(), &found)
	if errors.Is(err, client.ErrNotFound) {
		// Someone deleted it by hand. Forget it, so the next plan adds it back.
		r.State.RemoveResource(ctx)
		return
	}
	if err != nil {
		r.Diagnostics.AddError("Could not read "+name.ValueString(), err.Error())
		return
	}
	r.Diagnostics.Append(r.State.Set(ctx, sourceModel{
		Name: name, Owner: types.StringValue(found.Owner), Domain: types.StringValue(found.Domain),
		Type: types.StringValue(found.Type), Description: optional(found.Description), Settings: found.Settings,
	})...)
}

func (s *sourceResource) Delete(ctx context.Context, q resource.DeleteRequest, r *resource.DeleteResponse) {
	var name types.String
	r.Diagnostics.Append(q.State.GetAttribute(ctx, path.Root("name"), &name)...)
	s.remove(ctx, "sources", name.ValueString(), &r.Diagnostics)
}

// ---- lagoon_term ----

type termResource struct{ base }

type termModel struct {
	Name       types.String `tfsdk:"name"`
	Definition types.String `tfsdk:"definition"`
	Broader    types.String `tfsdk:"broader"`
}

func (*termResource) Metadata(_ context.Context, _ resource.MetadataRequest, r *resource.MetadataResponse) {
	r.TypeName = "lagoon_term"
}

func (*termResource) Schema(_ context.Context, _ resource.SchemaRequest, r *resource.SchemaResponse) {
	r.Schema = schema.Schema{
		Description: "A business glossary term.",
		Attributes: map[string]schema.Attribute{
			"name":       schema.StringAttribute{Required: true, PlanModifiers: fixedName},
			"definition": schema.StringAttribute{Required: true},
			"broader":    schema.StringAttribute{Optional: true, Description: "The wider term this one belongs to."},
		},
	}
}

func (m termModel) body() client.Term {
	return client.Term{Name: m.Name.ValueString(), Definition: m.Definition.ValueString(), Broader: m.Broader.ValueString()}
}

func (t *termResource) Create(ctx context.Context, q resource.CreateRequest, r *resource.CreateResponse) {
	var m termModel
	r.Diagnostics.Append(q.Plan.Get(ctx, &m)...)
	t.save(ctx, "terms", m.Name.ValueString(), m.body(), &r.Diagnostics)
	if !r.Diagnostics.HasError() {
		r.Diagnostics.Append(r.State.Set(ctx, m)...)
	}
}

func (t *termResource) Update(ctx context.Context, q resource.UpdateRequest, r *resource.UpdateResponse) {
	var m termModel
	r.Diagnostics.Append(q.Plan.Get(ctx, &m)...)
	t.save(ctx, "terms", m.Name.ValueString(), m.body(), &r.Diagnostics)
	if !r.Diagnostics.HasError() {
		r.Diagnostics.Append(r.State.Set(ctx, m)...)
	}
}

func (t *termResource) Read(ctx context.Context, q resource.ReadRequest, r *resource.ReadResponse) {
	var name types.String
	r.Diagnostics.Append(q.State.GetAttribute(ctx, path.Root("name"), &name)...)
	if r.Diagnostics.HasError() {
		return
	}
	var found client.Term
	err := t.api.Get(ctx, "terms", name.ValueString(), &found)
	if errors.Is(err, client.ErrNotFound) {
		r.State.RemoveResource(ctx)
		return
	}
	if err != nil {
		r.Diagnostics.AddError("Could not read "+name.ValueString(), err.Error())
		return
	}
	r.Diagnostics.Append(r.State.Set(ctx, termModel{
		Name: name, Definition: types.StringValue(found.Definition), Broader: optional(found.Broader)})...)
}

func (t *termResource) Delete(ctx context.Context, q resource.DeleteRequest, r *resource.DeleteResponse) {
	var name types.String
	r.Diagnostics.Append(q.State.GetAttribute(ctx, path.Root("name"), &name)...)
	t.remove(ctx, "terms", name.ValueString(), &r.Diagnostics)
}
