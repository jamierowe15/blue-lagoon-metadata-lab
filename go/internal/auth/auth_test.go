// SPDX-License-Identifier: MIT

package auth

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/devissuer"
)

const audience = "blue-lagoon"

func setup(t *testing.T) (*devissuer.Issuer, *Verifier) {
	t.Helper()
	issuer, err := devissuer.New("https://issuer.test")
	if err != nil {
		t.Fatal(err)
	}
	keys := filepath.Join(t.TempDir(), "keys.json")
	if err := os.WriteFile(keys, issuer.JWKS(), 0o600); err != nil {
		t.Fatal(err)
	}
	return issuer, NewVerifier(Policy{
		Issuers: []Issuer{{Name: "dev", Issuer: issuer.URL, Audience: audience, JWKSFile: keys}},
		Rules:   []Rule{{Role: "scanner", Issuer: "dev", Claims: map[string]string{"repository_id": "42", "environment": "lab"}}},
	})
}

func TestGoodTokenGetsItsRole(t *testing.T) {
	issuer, verifier := setup(t)
	token := issuer.Token(audience, map[string]any{"repository_id": "42", "environment": "lab"})
	identity, err := verifier.Verify(context.Background(), token)
	if err != nil {
		t.Fatal(err)
	}
	if !identity.Roles["scanner"] || identity.Subject != "dev|dev-user" {
		t.Fatalf("got %+v", identity)
	}
}

func TestPartialClaimMatchGetsNoRole(t *testing.T) {
	issuer, verifier := setup(t)
	identity, err := verifier.Verify(context.Background(), issuer.Token(audience, map[string]any{"repository_id": "42"}))
	if err != nil || len(identity.Roles) != 0 {
		t.Fatalf("roles %v, error %v", identity.Roles, err)
	}
}

func TestBadTokensAreRefused(t *testing.T) {
	issuer, verifier := setup(t)
	stranger, _ := devissuer.New(issuer.URL)
	good := issuer.Token(audience, nil)
	parts := strings.Split(good, ".")
	claims := map[string]any{"iss": issuer.URL, "aud": audience, "exp": time.Now().Add(time.Hour).Unix()}

	for name, token := range map[string]string{
		"empty":                "",
		"not a token":          "hello",
		"other audience":       issuer.Token("someone-else", nil),
		"unknown issuer":       issuer.Token(audience, map[string]any{"iss": "https://evil.test"}),
		"expired":              issuer.Token(audience, map[string]any{"exp": time.Now().Add(-time.Hour).Unix()}),
		"not valid yet":        issuer.Token(audience, map[string]any{"nbf": time.Now().Add(time.Hour).Unix()}),
		"no expiry":            issuer.Token(audience, map[string]any{"exp": nil}),
		"signed by a stranger": stranger.Token(audience, nil),
		"algorithm none":       issuer.Sign(map[string]any{"alg": "none", "kid": "dev"}, claims),
		"unknown key":          issuer.Sign(map[string]any{"alg": "RS256", "kid": "other"}, claims),
		"changed claims":       parts[0] + "." + strings.Split(issuer.Token(audience, map[string]any{"sub": "admin"}), ".")[1] + "." + parts[2],
	} {
		if _, err := verifier.Verify(context.Background(), token); err == nil {
			t.Errorf("%s: token was accepted", name)
		}
	}
}

func TestPolicyRefusesUnsafeFiles(t *testing.T) {
	for name, text := range map[string]string{
		"missing variable": `{"rules":[{"role":"a","claims":{"x":"${LAGOON_NOT_SET}"}}]}`,
		"rule for anyone":  `{"rules":[{"role":"a","claims":{}}]}`,
	} {
		path := filepath.Join(t.TempDir(), "access.json")
		if err := os.WriteFile(path, []byte(text), 0o600); err != nil {
			t.Fatal(err)
		}
		if _, err := LoadPolicy(path); err == nil {
			t.Errorf("%s: policy was accepted", name)
		}
	}
}
