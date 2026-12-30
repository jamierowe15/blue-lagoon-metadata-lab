// SPDX-License-Identifier: MIT

// Package api serves the catalogue over HTTP.
package api

import (
	"context"
	_ "embed" // for the API description
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/auth"
	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/store"
)

//go:embed openapi.yaml
var openAPI []byte

const (
	maxBody  = 8 << 20
	maxLimit = 500
)

// kind describes one type of record: who may write it and what is valid.
type kind struct {
	stored string // name in the database
	writer string // role allowed to change it
	check  func(name string, raw []byte) error
}

var kinds = map[string]kind{
	"sources":  {"source", "steward", checkSource},
	"terms":    {"term", "steward", checkTerm},
	"catalogs": {"catalog", "scanner", checkCatalog},
	"lineage":  {"lineage", "scanner", checkLineage},
}

// Server holds what the handlers share.
type Server struct {
	store    *store.Store
	verifier *auth.Verifier
	metrics  *metrics
	log      *slog.Logger
}

// New builds a Server.
func New(s *store.Store, v *auth.Verifier, log *slog.Logger) *Server {
	return &Server{store: s, verifier: v, metrics: newMetrics(), log: log}
}

// Handler returns every route. Only the first four work without a token.
func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) { io.WriteString(w, "ok\n") })
	mux.HandleFunc("GET /readyz", s.ready)
	mux.HandleFunc("GET /metrics", s.serveMetrics)
	mux.HandleFunc("GET /openapi.yaml", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/yaml")
		w.Write(openAPI)
	})

	for path, k := range kinds {
		mux.HandleFunc("GET /v1/"+path, s.allow("", s.list(k)))
		mux.HandleFunc("GET /v1/"+path+"/{name}", s.allow("", s.get(k)))
		mux.HandleFunc("PUT /v1/"+path+"/{name}", s.allow(k.writer, s.put(k)))
		mux.HandleFunc("DELETE /v1/"+path+"/{name}", s.allow(k.writer, s.remove(k)))
	}
	mux.HandleFunc("GET /v1/columns", s.allow("", s.columns))
	mux.HandleFunc("GET /v1/changes", s.allow("", s.changes))
	mux.HandleFunc("GET /v1/audit", s.allow("steward", s.audit))
	return s.observe(mux)
}

type recorder struct {
	http.ResponseWriter
	code int
}

func (r *recorder) WriteHeader(code int) {
	r.code = code
	r.ResponseWriter.WriteHeader(code)
}

func (s *Server) observe(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rec := &recorder{ResponseWriter: w, code: http.StatusOK}
		next.ServeHTTP(rec, r)
		// The route pattern, not the address, so names cannot flood the metrics.
		route := r.Pattern
		if route == "" {
			route = "unmatched"
		}
		s.metrics.observe(route, rec.code, time.Since(start))
	})
}

type identityKey struct{}

// allow checks the token first, then the role. An empty role means any known role.
func (s *Server) allow(role string, next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		token, found := strings.CutPrefix(r.Header.Get("Authorization"), "Bearer ")
		if !found {
			problem(w, http.StatusUnauthorized, "a bearer token is required")
			return
		}
		identity, err := s.verifier.Verify(r.Context(), token)
		if errors.Is(err, auth.ErrInvalidToken) {
			s.log.Warn("token refused", "reason", err.Error())
			problem(w, http.StatusUnauthorized, "the token is not valid")
			return
		}
		if err != nil {
			s.fail(w, r, err)
			return
		}
		if len(identity.Roles) == 0 || (role != "" && !identity.Roles[role]) {
			s.log.Warn("role missing", "subject", identity.Subject, "needs", role)
			problem(w, http.StatusForbidden, "your role does not allow this")
			return
		}
		next(w, r.WithContext(context.WithValue(r.Context(), identityKey{}, identity)))
	}
}

func actor(r *http.Request) string {
	return r.Context().Value(identityKey{}).(*auth.Identity).Subject
}

func (s *Server) ready(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := context.WithTimeout(r.Context(), 2*time.Second)
	defer cancel()
	if err := s.store.Ping(ctx); err != nil {
		problem(w, http.StatusServiceUnavailable, "the database is not reachable")
		return
	}
	io.WriteString(w, "ready\n")
}

func (s *Server) list(k kind) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		limit, err := pageSize(r)
		if err != nil {
			problem(w, http.StatusBadRequest, err.Error())
			return
		}
		records, err := s.store.List(r.Context(), k.stored, r.URL.Query().Get("after"), limit)
		if err != nil {
			s.fail(w, r, err)
			return
		}
		next := ""
		if len(records) == limit {
			next = records[limit-1].Name
		}
		reply(w, map[string]any{"items": records, "next": next})
	}
}

func (s *Server) get(k kind) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		record, err := s.store.Get(r.Context(), k.stored, r.PathValue("name"))
		if err != nil {
			s.fail(w, r, err)
			return
		}
		w.Header().Set("ETag", strconv.Quote(strconv.Itoa(record.Version)))
		reply(w, record)
	}
}

func (s *Server) put(k kind) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		name := r.PathValue("name")
		raw, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxBody))
		if err != nil {
			problem(w, http.StatusRequestEntityTooLarge, "the request is too large")
			return
		}
		if err := k.check(name, raw); err != nil {
			problem(w, http.StatusUnprocessableEntity, err.Error())
			return
		}
		expected := 0
		if match := r.Header.Get("If-Match"); match != "" {
			if expected, err = strconv.Atoi(strings.Trim(match, `"`)); err != nil || expected < 1 {
				problem(w, http.StatusBadRequest, "If-Match must be a version number")
				return
			}
		}
		var diff store.Diff
		if k.stored == "catalog" {
			// A scan result only makes sense for a source somebody owns.
			if _, err := s.store.Get(r.Context(), "source", name); errors.Is(err, store.ErrNotFound) {
				problem(w, http.StatusUnprocessableEntity, "onboard the source before scanning it")
				return
			}
			diff = diffCatalog(name)
		}
		record, err := s.store.Put(r.Context(), actor(r), k.stored, name, raw, expected, diff)
		if err != nil {
			s.fail(w, r, err)
			return
		}
		w.Header().Set("ETag", strconv.Quote(strconv.Itoa(record.Version)))
		reply(w, map[string]any{"name": name, "version": record.Version})
	}
}

func (s *Server) remove(k kind) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if err := s.store.Delete(r.Context(), actor(r), k.stored, r.PathValue("name")); err != nil {
			s.fail(w, r, err)
			return
		}
		w.WriteHeader(http.StatusNoContent)
	}
}

func (s *Server) columns(w http.ResponseWriter, r *http.Request) {
	limit, err := pageSize(r)
	if err != nil {
		problem(w, http.StatusBadRequest, err.Error())
		return
	}
	q := r.URL.Query()
	columns, err := s.store.Columns(r.Context(), store.ColumnFilter{
		Text: q.Get("q"), Label: q.Get("label"), Sensitivity: q.Get("sensitivity"),
		Status: q.Get("status"), After: q.Get("after"), Limit: limit,
	})
	if err != nil {
		s.fail(w, r, err)
		return
	}
	next := ""
	if len(columns) == limit {
		next = columns[limit-1].Path
	}
	reply(w, map[string]any{"items": columns, "next": next})
}

func (s *Server) changes(w http.ResponseWriter, r *http.Request) {
	changes, err := s.store.Changes(r.Context(), maxLimit)
	if err != nil {
		s.fail(w, r, err)
		return
	}
	reply(w, map[string]any{"items": changes})
}

func (s *Server) audit(w http.ResponseWriter, r *http.Request) {
	entries, err := s.store.Audit(r.Context(), maxLimit)
	if err != nil {
		s.fail(w, r, err)
		return
	}
	reply(w, map[string]any{"items": entries})
}

// fail turns an error into an answer. Unexpected details go to the log only.
func (s *Server) fail(w http.ResponseWriter, r *http.Request, err error) {
	switch {
	case errors.Is(err, store.ErrNotFound):
		problem(w, http.StatusNotFound, "not found")
	case errors.Is(err, store.ErrConflict):
		problem(w, http.StatusPreconditionFailed, "someone else changed this record first")
	default:
		s.log.Error("request failed", "path", r.URL.Path, "error", err.Error())
		problem(w, http.StatusInternalServerError, "something went wrong")
	}
}

func pageSize(r *http.Request) (int, error) {
	text := r.URL.Query().Get("limit")
	if text == "" {
		return 100, nil
	}
	limit, err := strconv.Atoi(text)
	if err != nil || limit < 1 || limit > maxLimit {
		return 0, fmt.Errorf("limit must be between 1 and %d", maxLimit)
	}
	return limit, nil
}

func reply(w http.ResponseWriter, body any) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(body)
}

func problem(w http.ResponseWriter, code int, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	json.NewEncoder(w).Encode(map[string]string{"error": message})
}
