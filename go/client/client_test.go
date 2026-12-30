// SPDX-License-Identifier: MIT

package client

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
)

func serve(t *testing.T, statuses ...int) (*Client, *int) {
	calls := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(statuses[min(calls, len(statuses)-1)])
		calls++
	}))
	t.Cleanup(server.Close)
	c, err := New(server.URL, "token", "")
	if err != nil {
		t.Fatal(err)
	}
	return c, &calls
}

func TestRetriesServerErrorsThenSucceeds(t *testing.T) {
	c, calls := serve(t, 503, 200)
	if err := c.Put(context.Background(), "sources", "a", Source{}); err != nil || *calls != 2 {
		t.Fatalf("error %v after %d calls", err, *calls)
	}
}

func TestDoesNotRetryARefusal(t *testing.T) {
	c, calls := serve(t, 403)
	if err := c.Put(context.Background(), "sources", "a", Source{}); err == nil || *calls != 1 {
		t.Fatalf("error %v after %d calls", err, *calls)
	}
}

func TestMissingRecords(t *testing.T) {
	c, _ := serve(t, 404)
	if err := c.Get(context.Background(), "sources", "a", &Source{}); !errors.Is(err, ErrNotFound) {
		t.Fatal(err)
	}
	if err := c.Delete(context.Background(), "sources", "a"); err != nil {
		t.Fatal(err)
	}
}
