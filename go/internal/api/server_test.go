// SPDX-License-Identifier: MIT

package api

import (
	"context"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/auth"
	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/devissuer"
	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/store"
)

const (
	source  = `{"name":"demo","owner":"a@example.com","domain":"Demo","type":"csv","settings":{"location":"data"}}`
	scanOne = `{"tables":[{"name":"t","row_count":1,"columns":[{"name":"a","data_type":"text","nullable":true,"label":"Email","sensitivity":"Confidential","score":1,"status":"tagged","evidence":["x"]}]}]}`
	scanTwo = `{"tables":[{"name":"t","row_count":1,"columns":[{"name":"a","data_type":"text","nullable":true,"label":null,"sensitivity":"Internal","score":0,"status":"none","evidence":[]},{"name":"b","data_type":"date","nullable":true,"label":null,"sensitivity":"Internal","score":0,"status":"none","evidence":[]}]}]}`
)

type harness struct {
	t      *testing.T
	url    string
	issuer *devissuer.Issuer
}

func start(t *testing.T) harness {
	t.Helper()
	dsn := os.Getenv("LAGOON_TEST_DSN")
	if dsn == "" {
		t.Skip("LAGOON_TEST_DSN is not set")
	}
	db, err := store.Open(context.Background(), dsn)
	if err != nil {
		t.Fatal(err)
	}
	issuer, err := devissuer.New("https://issuer.test")
	if err != nil {
		t.Fatal(err)
	}
	keys := filepath.Join(t.TempDir(), "keys.json")
	if err := os.WriteFile(keys, issuer.JWKS(), 0o600); err != nil {
		t.Fatal(err)
	}
	policy := auth.Policy{Issuers: []auth.Issuer{{Name: "dev", Issuer: issuer.URL, Audience: "blue-lagoon", JWKSFile: keys}}}
	for _, role := range []string{"reader", "scanner", "steward"} {
		policy.Rules = append(policy.Rules, auth.Rule{Role: role, Issuer: "dev", Claims: map[string]string{"job": role}})
	}
	server := httptest.NewServer(New(db, auth.NewVerifier(policy), slog.New(slog.NewTextHandler(io.Discard, nil))).Handler())
	t.Cleanup(server.Close)
	h := harness{t, server.URL, issuer}
	h.call("steward", "DELETE", "/v1/sources/demo", "")
	return h
}

func (h harness) call(role, method, path, body string, headers ...string) (int, string) {
	h.t.Helper()
	request, err := http.NewRequest(method, h.url+path, strings.NewReader(body))
	if err != nil {
		h.t.Fatal(err)
	}
	if role != "" {
		request.Header.Set("Authorization", "Bearer "+h.issuer.Token("blue-lagoon", map[string]any{"job": role}))
	}
	for i := 0; i < len(headers); i += 2 {
		request.Header.Set(headers[i], headers[i+1])
	}
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		h.t.Fatal(err)
	}
	defer response.Body.Close()
	raw, _ := io.ReadAll(response.Body)
	return response.StatusCode, string(raw)
}

func (h harness) want(code int, role, method, path, body string, headers ...string) string {
	h.t.Helper()
	got, text := h.call(role, method, path, body, headers...)
	if got != code {
		h.t.Fatalf("%s %s %s as %q: got %d, want %d: %s", method, path, body, role, got, code, text)
	}
	return text
}

func TestEachRoleCanOnlyDoItsOwnJob(t *testing.T) {
	h := start(t)
	h.want(401, "", "GET", "/v1/sources", "")
	h.want(403, "nobody", "GET", "/v1/sources", "")
	h.want(200, "reader", "GET", "/v1/sources", "")
	h.want(403, "reader", "PUT", "/v1/sources/demo", source)
	h.want(403, "scanner", "PUT", "/v1/sources/demo", source)
	h.want(200, "steward", "PUT", "/v1/sources/demo", source)
	h.want(403, "steward", "PUT", "/v1/catalogs/demo", scanOne)
	h.want(200, "scanner", "PUT", "/v1/catalogs/demo", scanOne)
	h.want(403, "scanner", "GET", "/v1/audit", "")
	if text := h.want(200, "steward", "GET", "/v1/audit", ""); !strings.Contains(text, `"actor":"dev|dev-user"`) {
		t.Fatal(text)
	}
}

func TestSourceRules(t *testing.T) {
	h := start(t)
	for name, body := range map[string]string{
		"other name":    strings.Replace(source, `"demo"`, `"other"`, 1),
		"bad owner":     strings.Replace(source, "a@example.com", "someone", 1),
		"unknown type":  strings.Replace(source, `"csv"`, `"fax"`, 1),
		"unknown field": strings.Replace(source, `"domain"`, `"extra":1,"domain"`, 1),
		"password":      strings.Replace(source, `"data"`, `"ftp://me:secret@host"`, 1),
		"secret as env": `{"name":"demo","owner":"a@example.com","domain":"D","type":"postgres","settings":{"dsn_env":"postgresql://a:b@c/d"}}`,
		"two documents": source + source,
	} {
		if code, _ := h.call("steward", "PUT", "/v1/sources/demo", body); code != 422 {
			t.Errorf("%s: got %d", name, code)
		}
	}
}

func TestCatalogueRefusesSampledValues(t *testing.T) {
	h := start(t)
	h.want(200, "steward", "PUT", "/v1/sources/demo", source)
	leaky := strings.Replace(scanOne, `"name":"a"`, `"name":"a","samples":["secret"]`, 1)
	h.want(422, "scanner", "PUT", "/v1/catalogs/demo", leaky)
}

func TestScanNeedsAnOnboardedSource(t *testing.T) {
	start(t).want(422, "scanner", "PUT", "/v1/catalogs/demo", scanOne)
}

func TestSecondScanRecordsWhatChanged(t *testing.T) {
	h := start(t)
	h.want(200, "steward", "PUT", "/v1/sources/demo", source)
	h.want(200, "scanner", "PUT", "/v1/catalogs/demo", scanOne)
	h.want(200, "scanner", "PUT", "/v1/catalogs/demo", scanTwo)
	var page struct{ Items []store.Change }
	if err := json.Unmarshal([]byte(h.want(200, "reader", "GET", "/v1/changes", "")), &page); err != nil {
		t.Fatal(err)
	}
	got := map[string]bool{}
	for _, c := range page.Items[:3] {
		got[c.Path+" "+c.Change+" "+c.Before+">"+c.After] = true
	}
	for _, want := range []string{
		"demo.t.a label_changed Email>", "demo.t.a sensitivity_changed Confidential>Internal", "demo.t.b column_added >date",
	} {
		if !got[want] {
			t.Errorf("missing %q in %v", want, got)
		}
	}
}

func TestStaleUpdateIsRefused(t *testing.T) {
	h := start(t)
	h.want(200, "steward", "PUT", "/v1/sources/demo", source)
	h.want(200, "steward", "PUT", "/v1/sources/demo", source, "If-Match", `"1"`)
	h.want(412, "steward", "PUT", "/v1/sources/demo", source, "If-Match", `"1"`)
}

func TestColumnSearch(t *testing.T) {
	h := start(t)
	h.want(200, "steward", "PUT", "/v1/sources/demo", source)
	h.want(200, "scanner", "PUT", "/v1/catalogs/demo", scanTwo)
	if text := h.want(200, "reader", "GET", "/v1/columns?q=demo.t.&limit=1", ""); !strings.Contains(text, `"next":"demo.t.a"`) {
		t.Fatal(text)
	}
	if text := h.want(200, "reader", "GET", "/v1/columns?q=demo.t.&after=demo.t.a", ""); !strings.Contains(text, "demo.t.b") {
		t.Fatal(text)
	}
	h.want(400, "reader", "GET", "/v1/columns?limit=100000", "")
}

func TestMetricsCountRefusals(t *testing.T) {
	h := start(t)
	h.want(401, "", "GET", "/v1/sources", "")
	if text := h.want(200, "", "GET", "/metrics", ""); !strings.Contains(text, "lagoon_refused_requests_total 1") {
		t.Fatal(text)
	}
}
