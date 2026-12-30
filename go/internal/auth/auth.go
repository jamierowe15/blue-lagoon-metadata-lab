// SPDX-License-Identifier: MIT

// Package auth checks sign-in tokens from identity providers we trust.
//
// There are no user accounts or shared passwords here. GitHub Actions or
// Kubernetes signs a short-lived token, and this package checks the signature,
// who issued it, who it is for and whether it is still valid.
package auth

import (
	"context"
	"crypto"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

// Issuer is an identity provider we trust. Its public keys come from a URL,
// or from a file when the provider cannot be reached over the network.
type Issuer struct {
	Name     string `json:"name"`
	Issuer   string `json:"issuer"`
	Audience string `json:"audience"`
	JWKSURL  string `json:"jwks_url,omitempty"`
	JWKSFile string `json:"jwks_file,omitempty"`
}

// Rule gives a role to tokens from one issuer whose claims all match.
type Rule struct {
	Role   string            `json:"role"`
	Issuer string            `json:"issuer"`
	Claims map[string]string `json:"claims"`
}

// Policy is the whole access configuration, kept in Git as access.json.
type Policy struct {
	Issuers []Issuer `json:"issuers"`
	Rules   []Rule   `json:"rules"`
}

// Identity is a caller whose token passed every check.
type Identity struct {
	Subject string
	Roles   map[string]bool
}

// ErrInvalidToken is the only reason callers are given. Details go to the log.
var ErrInvalidToken = errors.New("invalid token")

const clockSkew = 30 * time.Second

// LoadPolicy reads a policy file and fills in ${NAME} from the environment.
func LoadPolicy(path string) (Policy, error) {
	var policy Policy
	raw, err := os.ReadFile(path)
	if err != nil {
		return policy, err
	}
	var missing []string
	text := os.Expand(string(raw), func(name string) string {
		value := os.Getenv(name)
		if value == "" {
			missing = append(missing, name)
		}
		return value
	})
	if len(missing) > 0 {
		// An empty value could match tokens it should not, so refuse to start.
		return policy, fmt.Errorf("access policy needs these variables: %v", missing)
	}
	if err := json.Unmarshal([]byte(text), &policy); err != nil {
		return policy, err
	}
	for _, rule := range policy.Rules {
		if len(rule.Claims) == 0 {
			return policy, fmt.Errorf("rule for role %q has no claims, so it would match everyone", rule.Role)
		}
	}
	return policy, nil
}

type keySet struct {
	keys    map[string]*rsa.PublicKey
	fetched time.Time
}

// Verifier checks tokens against a policy.
type Verifier struct {
	policy Policy
	http   *http.Client
	now    func() time.Time
	mu     sync.Mutex
	cache  map[string]keySet
}

// NewVerifier builds a Verifier for the given policy.
func NewVerifier(policy Policy) *Verifier {
	return &Verifier{
		policy: policy,
		http:   &http.Client{Timeout: 5 * time.Second},
		now:    time.Now,
		cache:  map[string]keySet{},
	}
}

// Verify checks a token and returns who it belongs to and their roles.
func (v *Verifier) Verify(ctx context.Context, token string) (*Identity, error) {
	parts := strings.Split(token, ".")
	if len(parts) != 3 {
		return nil, fmt.Errorf("%w: not a JWT", ErrInvalidToken)
	}
	var header struct{ Alg, Kid string }
	if err := decode(parts[0], &header); err != nil {
		return nil, err
	}
	// Fixing the algorithm blocks the classic "alg: none" forgery.
	if header.Alg != "RS256" {
		return nil, fmt.Errorf("%w: algorithm %q", ErrInvalidToken, header.Alg)
	}
	var claims map[string]any
	if err := decode(parts[1], &claims); err != nil {
		return nil, err
	}

	issuer, err := v.issuer(claims)
	if err != nil {
		return nil, err
	}
	key, err := v.key(ctx, issuer, header.Kid)
	if err != nil {
		return nil, err
	}
	signature, err := base64.RawURLEncoding.DecodeString(parts[2])
	if err != nil {
		return nil, fmt.Errorf("%w: signature encoding", ErrInvalidToken)
	}
	digest := sha256.Sum256([]byte(parts[0] + "." + parts[1]))
	if rsa.VerifyPKCS1v15(key, crypto.SHA256, digest[:], signature) != nil {
		return nil, fmt.Errorf("%w: bad signature", ErrInvalidToken)
	}
	if err := v.checkTimes(claims); err != nil {
		return nil, err
	}

	subject, _ := claims["sub"].(string)
	return &Identity{Subject: issuer.Name + "|" + subject, Roles: v.roles(issuer, claims)}, nil
}

func (v *Verifier) issuer(claims map[string]any) (Issuer, error) {
	for _, issuer := range v.policy.Issuers {
		if claims["iss"] == issuer.Issuer {
			if !hasAudience(claims["aud"], issuer.Audience) {
				return Issuer{}, fmt.Errorf("%w: wrong audience", ErrInvalidToken)
			}
			return issuer, nil
		}
	}
	return Issuer{}, fmt.Errorf("%w: unknown issuer", ErrInvalidToken)
}

// hasAudience handles both forms the JWT standard allows: text or a list.
func hasAudience(claim any, want string) bool {
	switch aud := claim.(type) {
	case string:
		return aud == want
	case []any:
		for _, a := range aud {
			if a == want {
				return true
			}
		}
	}
	return false
}

func (v *Verifier) checkTimes(claims map[string]any) error {
	now := v.now()
	expires, ok := claims["exp"].(float64)
	if !ok || now.After(time.Unix(int64(expires), 0).Add(clockSkew)) {
		return fmt.Errorf("%w: expired", ErrInvalidToken)
	}
	if start, ok := claims["nbf"].(float64); ok && now.Before(time.Unix(int64(start), 0).Add(-clockSkew)) {
		return fmt.Errorf("%w: not valid yet", ErrInvalidToken)
	}
	return nil
}

func (v *Verifier) roles(issuer Issuer, claims map[string]any) map[string]bool {
	roles := map[string]bool{}
	for _, rule := range v.policy.Rules {
		if rule.Issuer != issuer.Name {
			continue
		}
		matched := true
		for name, want := range rule.Claims {
			if got, _ := claims[name].(string); got != want {
				matched = false
			}
		}
		if matched {
			roles[rule.Role] = true
		}
	}
	return roles
}

// key returns the public key with this ID. Unknown IDs trigger a refresh, since
// providers rotate keys, but at most once a minute so bad tokens cannot flood them.
func (v *Verifier) key(ctx context.Context, issuer Issuer, kid string) (*rsa.PublicKey, error) {
	v.mu.Lock()
	defer v.mu.Unlock()
	set, known := v.cache[issuer.Name]
	stale := v.now().Sub(set.fetched) > time.Hour
	_, found := set.keys[kid]
	if !known || stale || (!found && v.now().Sub(set.fetched) > time.Minute) {
		keys, err := v.load(ctx, issuer)
		if err != nil {
			return nil, fmt.Errorf("load keys for %s: %w", issuer.Name, err)
		}
		set = keySet{keys: keys, fetched: v.now()}
		v.cache[issuer.Name] = set
	}
	if key, ok := set.keys[kid]; ok {
		return key, nil
	}
	return nil, fmt.Errorf("%w: unknown key", ErrInvalidToken)
}

func (v *Verifier) load(ctx context.Context, issuer Issuer) (map[string]*rsa.PublicKey, error) {
	if issuer.JWKSFile != "" {
		raw, err := os.ReadFile(issuer.JWKSFile)
		if err != nil {
			return nil, err
		}
		return ParseKeys(raw)
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, issuer.JWKSURL, nil)
	if err != nil {
		return nil, err
	}
	response, err := v.http.Do(request)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("key server answered %d", response.StatusCode)
	}
	raw, err := io.ReadAll(io.LimitReader(response.Body, 1<<20))
	if err != nil {
		return nil, err
	}
	return ParseKeys(raw)
}

// ParseKeys reads RSA public keys from the standard JWKS format.
func ParseKeys(raw []byte) (map[string]*rsa.PublicKey, error) {
	var document struct {
		Keys []struct{ Kid, Kty, N, E string }
	}
	if err := json.Unmarshal(raw, &document); err != nil {
		return nil, err
	}
	keys := map[string]*rsa.PublicKey{}
	for _, k := range document.Keys {
		if k.Kty != "RSA" {
			continue
		}
		n, errN := base64.RawURLEncoding.DecodeString(k.N)
		e, errE := base64.RawURLEncoding.DecodeString(k.E)
		if errN != nil || errE != nil {
			return nil, errors.New("malformed RSA key")
		}
		keys[k.Kid] = &rsa.PublicKey{N: new(big.Int).SetBytes(n), E: int(new(big.Int).SetBytes(e).Int64())}
	}
	return keys, nil
}

func decode(part string, into any) error {
	raw, err := base64.RawURLEncoding.DecodeString(part)
	if err != nil {
		return fmt.Errorf("%w: encoding", ErrInvalidToken)
	}
	if err := json.Unmarshal(raw, into); err != nil {
		return fmt.Errorf("%w: content", ErrInvalidToken)
	}
	return nil
}
