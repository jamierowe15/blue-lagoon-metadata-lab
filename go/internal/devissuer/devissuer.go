// SPDX-License-Identifier: MIT

// Package devissuer is a stand-in identity provider for tests and local runs.
package devissuer

import (
	"crypto"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"math/big"
	"time"
)

// Issuer signs tokens with a key that exists only in memory.
type Issuer struct {
	URL string
	key *rsa.PrivateKey
}

// New creates an issuer with a fresh key.
func New(url string) (*Issuer, error) {
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	return &Issuer{URL: url, key: key}, err
}

// JWKS returns the public key in the format real providers publish.
func (i *Issuer) JWKS() []byte {
	enc := base64.RawURLEncoding.EncodeToString
	raw, _ := json.Marshal(map[string]any{"keys": []map[string]string{{
		"kid": "dev", "kty": "RSA", "alg": "RS256", "use": "sig",
		"n": enc(i.key.N.Bytes()), "e": enc(big.NewInt(int64(i.key.E)).Bytes()),
	}}})
	return raw
}

// Token signs a token. Extra claims replace the defaults.
func (i *Issuer) Token(audience string, extra map[string]any) string {
	now := time.Now()
	claims := map[string]any{
		"iss": i.URL, "aud": audience, "sub": "dev-user",
		"iat": now.Unix(), "exp": now.Add(5 * time.Minute).Unix(),
	}
	for name, value := range extra {
		claims[name] = value
	}
	return i.Sign(map[string]any{"alg": "RS256", "kid": "dev"}, claims)
}

// Sign signs any header and claims, so tests can build bad tokens too.
func (i *Issuer) Sign(header, claims map[string]any) string {
	h, _ := json.Marshal(header)
	c, _ := json.Marshal(claims)
	enc := base64.RawURLEncoding.EncodeToString
	body := enc(h) + "." + enc(c)
	digest := sha256.Sum256([]byte(body))
	signature, _ := rsa.SignPKCS1v15(rand.Reader, i.key, crypto.SHA256, digest[:])
	return body + "." + enc(signature)
}
