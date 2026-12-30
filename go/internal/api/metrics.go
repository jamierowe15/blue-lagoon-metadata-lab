// SPDX-License-Identifier: MIT

package api

import (
	"fmt"
	"net/http"
	"sort"
	"strings"
	"sync"
	"time"
)

type requestKey struct{ route, code string }

type metrics struct {
	mu       sync.Mutex
	requests map[requestKey]int
	seconds  map[string]float64
	refused  int
}

func newMetrics() *metrics {
	return &metrics{requests: map[requestKey]int{}, seconds: map[string]float64{}}
}

func (m *metrics) observe(route string, code int, took time.Duration) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.requests[requestKey{route, fmt.Sprint(code)}]++
	m.seconds[route] += took.Seconds()
	if code == http.StatusUnauthorized || code == http.StatusForbidden {
		m.refused++
	}
}

// serveMetrics writes the plain text format that Prometheus reads.
func (s *Server) serveMetrics(w http.ResponseWriter, r *http.Request) {
	sources, lastScan, columns, err := s.store.Stats(r.Context())
	if err != nil {
		s.fail(w, r, err)
		return
	}
	var out strings.Builder
	head := func(name, kind, help string) {
		fmt.Fprintf(&out, "# HELP %s %s\n# TYPE %s %s\n", name, help, name, kind)
	}

	s.metrics.mu.Lock()
	keys := make([]requestKey, 0, len(s.metrics.requests))
	for key := range s.metrics.requests {
		keys = append(keys, key)
	}
	sort.Slice(keys, func(i, j int) bool {
		return keys[i].route+keys[i].code < keys[j].route+keys[j].code
	})
	head("lagoon_http_requests_total", "counter", "Requests answered, by route and status code.")
	for _, key := range keys {
		fmt.Fprintf(&out, "lagoon_http_requests_total{route=%q,code=%q} %d\n", key.route, key.code, s.metrics.requests[key])
	}
	routes := make([]string, 0, len(s.metrics.seconds))
	for route := range s.metrics.seconds {
		routes = append(routes, route)
	}
	sort.Strings(routes)
	head("lagoon_http_request_seconds_total", "counter", "Time spent answering, by route.")
	for _, route := range routes {
		fmt.Fprintf(&out, "lagoon_http_request_seconds_total{route=%q} %f\n", route, s.metrics.seconds[route])
	}
	head("lagoon_refused_requests_total", "counter", "Requests refused for a bad token or a missing role.")
	fmt.Fprintf(&out, "lagoon_refused_requests_total %d\n", s.metrics.refused)
	s.metrics.mu.Unlock()

	head("lagoon_sources", "gauge", "Onboarded sources.")
	fmt.Fprintf(&out, "lagoon_sources %d\n", sources)
	names := make([]string, 0, len(lastScan))
	for name := range lastScan {
		names = append(names, name)
	}
	sort.Strings(names)
	head("lagoon_last_scan_timestamp_seconds", "gauge", "When each source was last scanned.")
	for _, name := range names {
		fmt.Fprintf(&out, "lagoon_last_scan_timestamp_seconds{source=%q} %d\n", name, lastScan[name].Unix())
	}
	head("lagoon_columns", "gauge", "Scanned columns, by sensitivity and status.")
	for _, c := range columns {
		fmt.Fprintf(&out, "lagoon_columns{sensitivity=%q,status=%q} %d\n", c.Sensitivity, c.Status, c.Count)
	}
	w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
	fmt.Fprint(w, out.String())
}
