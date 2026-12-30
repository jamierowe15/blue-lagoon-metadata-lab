// SPDX-License-Identifier: MIT

// Package client is a small, reusable Go client for the catalogue API.
package client

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"
)

// ErrNotFound means the API has no such record.
var ErrNotFound = errors.New("not found")

// Source describes a data source and who owns it.
type Source struct {
	Name        string            `json:"name"`
	Owner       string            `json:"owner"`
	Domain      string            `json:"domain"`
	Type        string            `json:"type"`
	Description string            `json:"description,omitempty"`
	Settings    map[string]string `json:"settings"`
}

// Term is a business glossary entry.
type Term struct {
	Name       string `json:"name"`
	Definition string `json:"definition"`
	Broader    string `json:"broader,omitempty"`
}

// Client talks to the API.
type Client struct {
	base  string
	token string
	http  *http.Client
}

// New builds a client. caFile is optional and trusts a private certificate authority.
func New(base, token, caFile string) (*Client, error) {
	transport := http.DefaultTransport.(*http.Transport).Clone()
	if caFile != "" {
		pem, err := os.ReadFile(caFile)
		if err != nil {
			return nil, err
		}
		pool := x509.NewCertPool()
		if !pool.AppendCertsFromPEM(pem) {
			return nil, fmt.Errorf("%s holds no certificate", caFile)
		}
		transport.TLSClientConfig = &tls.Config{RootCAs: pool, MinVersion: tls.VersionTLS12}
	}
	return &Client{
		base: strings.TrimRight(base, "/"), token: token,
		http: &http.Client{Timeout: 15 * time.Second, Transport: transport},
	}, nil
}

// Put creates or replaces a record. Kind is "sources" or "terms".
func (c *Client) Put(ctx context.Context, kind, name string, body any) error {
	return c.do(ctx, http.MethodPut, kind, name, body, nil)
}

// Get reads a record's body.
func (c *Client) Get(ctx context.Context, kind, name string, into any) error {
	var record struct{ Body json.RawMessage }
	if err := c.do(ctx, http.MethodGet, kind, name, nil, &record); err != nil {
		return err
	}
	return json.Unmarshal(record.Body, into)
}

// Delete removes a record. Removing one that is already gone is not an error.
func (c *Client) Delete(ctx context.Context, kind, name string) error {
	err := c.do(ctx, http.MethodDelete, kind, name, nil, nil)
	if errors.Is(err, ErrNotFound) {
		return nil
	}
	return err
}

const attempts = 4

// do sends a request and retries brief failures. That is safe because every
// call here gives the same result when it is repeated.
func (c *Client) do(ctx context.Context, method, kind, name string, body, into any) error {
	payload, err := json.Marshal(body)
	if err != nil {
		return err
	}
	var last error
	for attempt := range attempts {
		if attempt > 0 {
			select {
			case <-ctx.Done():
				return ctx.Err()
			case <-time.After(time.Duration(200<<attempt) * time.Millisecond):
			}
		}
		request, err := http.NewRequestWithContext(ctx, method,
			c.base+"/v1/"+kind+"/"+url.PathEscape(name), bytes.NewReader(payload))
		if err != nil {
			return err
		}
		request.Header.Set("Authorization", "Bearer "+c.token)
		request.Header.Set("Content-Type", "application/json")
		response, err := c.http.Do(request)
		if err != nil {
			last = err
			continue
		}
		raw, err := io.ReadAll(io.LimitReader(response.Body, 8<<20))
		response.Body.Close()
		if err != nil {
			last = err
			continue
		}
		switch {
		case response.StatusCode == http.StatusNotFound:
			return ErrNotFound
		case response.StatusCode >= 500:
			last = fmt.Errorf("API answered %d", response.StatusCode)
			continue
		case response.StatusCode >= 400:
			return fmt.Errorf("API answered %d: %s", response.StatusCode, strings.TrimSpace(string(raw)))
		case into != nil:
			return json.Unmarshal(raw, into)
		}
		return nil
	}
	return fmt.Errorf("gave up after %d attempts: %w", attempts, last)
}
