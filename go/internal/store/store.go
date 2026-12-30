// SPDX-License-Identifier: MIT

// Package store keeps catalogue records in PostgreSQL, so any number of API
// copies can run at once without disagreeing.
package store

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"

	_ "github.com/lib/pq" // PostgreSQL driver
)

var (
	// ErrNotFound means there is no record with that name.
	ErrNotFound = errors.New("not found")
	// ErrConflict means someone else changed the record first.
	ErrConflict = errors.New("version conflict")
)

const schema = `
CREATE TABLE IF NOT EXISTS records (
	kind text NOT NULL, name text NOT NULL, body jsonb NOT NULL,
	version integer NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
	PRIMARY KEY (kind, name));
CREATE TABLE IF NOT EXISTS audit (
	id bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(),
	actor text NOT NULL, action text NOT NULL, kind text NOT NULL, name text NOT NULL);
CREATE TABLE IF NOT EXISTS changes (
	id bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(),
	path text NOT NULL, change text NOT NULL, before text NOT NULL, after text NOT NULL);`

// Record is one stored item: a source, a glossary term, a catalogue or lineage.
type Record struct {
	Name      string          `json:"name"`
	Version   int             `json:"version"`
	UpdatedAt time.Time       `json:"updated_at"`
	Body      json.RawMessage `json:"body"`
}

// AuditEntry says who did what, and when.
type AuditEntry struct {
	At     time.Time `json:"at"`
	Actor  string    `json:"actor"`
	Action string    `json:"action"`
	Kind   string    `json:"kind"`
	Name   string    `json:"name"`
}

// Change is one difference between two scans of the same source.
type Change struct {
	At     time.Time `json:"at"`
	Path   string    `json:"path"`
	Change string    `json:"change"`
	Before string    `json:"before"`
	After  string    `json:"after"`
}

// Store wraps the database connection pool.
type Store struct{ db *sql.DB }

// Open connects and creates the tables if they are missing.
func Open(ctx context.Context, dsn string) (*Store, error) {
	db, err := sql.Open("postgres", dsn)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(20)
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	// Copies that start together would race to create the tables, so take turns.
	if _, err := tx.ExecContext(ctx, "SELECT pg_advisory_xact_lock(20261223)"); err != nil {
		return nil, err
	}
	if _, err := tx.ExecContext(ctx, schema); err != nil {
		return nil, err
	}
	return &Store{db: db}, tx.Commit()
}

// Ping reports whether the database answers.
func (s *Store) Ping(ctx context.Context) error { return s.db.PingContext(ctx) }

// Get returns one record.
func (s *Store) Get(ctx context.Context, kind, name string) (Record, error) {
	record := Record{Name: name}
	err := s.db.QueryRowContext(ctx,
		"SELECT version, updated_at, body FROM records WHERE kind = $1 AND name = $2", kind, name).
		Scan(&record.Version, &record.UpdatedAt, &record.Body)
	if errors.Is(err, sql.ErrNoRows) {
		return record, ErrNotFound
	}
	return record, err
}

// List returns records of a kind in name order, starting after a given name.
func (s *Store) List(ctx context.Context, kind, after string, limit int) ([]Record, error) {
	rows, err := s.db.QueryContext(ctx,
		`SELECT name, version, updated_at, body FROM records
		 WHERE kind = $1 AND name > $2 ORDER BY name LIMIT $3`, kind, after, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	records := []Record{}
	for rows.Next() {
		var r Record
		if err := rows.Scan(&r.Name, &r.Version, &r.UpdatedAt, &r.Body); err != nil {
			return nil, err
		}
		records = append(records, r)
	}
	return records, rows.Err()
}

// Diff compares the old and new body of a record. Old is nil for a new record.
type Diff func(old, new json.RawMessage) ([]Change, error)

// Put saves a record, its audit entry and its changes together, or not at all.
// An expected version of 0 means "do not check".
func (s *Store) Put(ctx context.Context, actor, kind, name string, body json.RawMessage, expected int, diff Diff) (Record, error) {
	record := Record{Name: name, Body: body}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return record, err
	}
	defer tx.Rollback()

	var old json.RawMessage
	var current int
	err = tx.QueryRowContext(ctx,
		"SELECT version, body FROM records WHERE kind = $1 AND name = $2 FOR UPDATE", kind, name).
		Scan(&current, &old)
	if err != nil && !errors.Is(err, sql.ErrNoRows) {
		return record, err
	}
	if expected != 0 && expected != current {
		return record, ErrConflict
	}
	err = tx.QueryRowContext(ctx, `
		INSERT INTO records (kind, name, body, version) VALUES ($1, $2, $3, 1)
		ON CONFLICT (kind, name) DO UPDATE
		SET body = EXCLUDED.body, version = records.version + 1, updated_at = now()
		RETURNING version, updated_at`, kind, name, string(body)).
		Scan(&record.Version, &record.UpdatedAt)
	if err != nil {
		return record, err
	}
	if diff != nil {
		changes, err := diff(old, body)
		if err != nil {
			return record, err
		}
		for _, c := range changes {
			if _, err := tx.ExecContext(ctx,
				"INSERT INTO changes (path, change, before, after) VALUES ($1, $2, $3, $4)",
				c.Path, c.Change, c.Before, c.After); err != nil {
				return record, err
			}
		}
	}
	if err := audit(ctx, tx, actor, "put", kind, name); err != nil {
		return record, err
	}
	return record, tx.Commit()
}

// Delete removes a record. Deleting a source also removes what was scanned from it.
func (s *Store) Delete(ctx context.Context, actor, kind, name string) error {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	result, err := tx.ExecContext(ctx, "DELETE FROM records WHERE kind = $1 AND name = $2", kind, name)
	if err != nil {
		return err
	}
	if count, _ := result.RowsAffected(); count == 0 {
		return ErrNotFound
	}
	if kind == "source" {
		if _, err := tx.ExecContext(ctx, "DELETE FROM records WHERE kind = 'catalog' AND name = $1", name); err != nil {
			return err
		}
	}
	if err := audit(ctx, tx, actor, "delete", kind, name); err != nil {
		return err
	}
	return tx.Commit()
}

func audit(ctx context.Context, tx *sql.Tx, actor, action, kind, name string) error {
	_, err := tx.ExecContext(ctx,
		"INSERT INTO audit (actor, action, kind, name) VALUES ($1, $2, $3, $4)", actor, action, kind, name)
	return err
}

// Audit returns the newest audit entries.
func (s *Store) Audit(ctx context.Context, limit int) ([]AuditEntry, error) {
	rows, err := s.db.QueryContext(ctx,
		"SELECT at, actor, action, kind, name FROM audit ORDER BY id DESC LIMIT $1", limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	entries := []AuditEntry{}
	for rows.Next() {
		var e AuditEntry
		if err := rows.Scan(&e.At, &e.Actor, &e.Action, &e.Kind, &e.Name); err != nil {
			return nil, err
		}
		entries = append(entries, e)
	}
	return entries, rows.Err()
}

// Changes returns the newest differences found between scans.
func (s *Store) Changes(ctx context.Context, limit int) ([]Change, error) {
	rows, err := s.db.QueryContext(ctx,
		"SELECT at, path, change, before, after FROM changes ORDER BY id DESC LIMIT $1", limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	changes := []Change{}
	for rows.Next() {
		var c Change
		if err := rows.Scan(&c.At, &c.Path, &c.Change, &c.Before, &c.After); err != nil {
			return nil, err
		}
		changes = append(changes, c)
	}
	return changes, rows.Err()
}

// ColumnCount is how many columns share a sensitivity and status.
type ColumnCount struct {
	Sensitivity, Status string
	Count               int
}

// Stats feeds the metrics page.
func (s *Store) Stats(ctx context.Context) (sources int, lastScan map[string]time.Time, columns []ColumnCount, err error) {
	if err = s.db.QueryRowContext(ctx, "SELECT count(*) FROM records WHERE kind = 'source'").Scan(&sources); err != nil {
		return
	}
	lastScan = map[string]time.Time{}
	rows, err := s.db.QueryContext(ctx, "SELECT name, updated_at FROM records WHERE kind = 'catalog'")
	if err != nil {
		return
	}
	defer rows.Close()
	for rows.Next() {
		var name string
		var at time.Time
		if err = rows.Scan(&name, &at); err != nil {
			return
		}
		lastScan[name] = at
	}
	if err = rows.Err(); err != nil {
		return
	}
	counts, err := s.db.QueryContext(ctx, `
		SELECT c->>'sensitivity', c->>'status', count(*)
		FROM records, jsonb_array_elements(body->'tables') t, jsonb_array_elements(t->'columns') c
		WHERE kind = 'catalog' GROUP BY 1, 2 ORDER BY 1, 2`)
	if err != nil {
		return
	}
	defer counts.Close()
	for counts.Next() {
		var c ColumnCount
		if err = counts.Scan(&c.Sensitivity, &c.Status, &c.Count); err != nil {
			return
		}
		columns = append(columns, c)
	}
	return sources, lastScan, columns, counts.Err()
}

// ColumnFilter narrows a column search. Empty fields match everything.
type ColumnFilter struct {
	Text, Label, Sensitivity, Status, After string
	Limit                                   int
}

// Column is one search result.
type Column struct {
	Path        string `json:"path"`
	Label       string `json:"label"`
	Sensitivity string `json:"sensitivity"`
	Status      string `json:"status"`
}

// Columns searches every scanned column.
func (s *Store) Columns(ctx context.Context, f ColumnFilter) ([]Column, error) {
	rows, err := s.db.QueryContext(ctx, `
		SELECT path, label, sensitivity, status FROM (
			SELECT name || '.' || (t->>'name') || '.' || (c->>'name') AS path,
			       COALESCE(c->>'label', '') AS label,
			       c->>'sensitivity' AS sensitivity, c->>'status' AS status
			FROM records, jsonb_array_elements(body->'tables') t, jsonb_array_elements(t->'columns') c
			WHERE kind = 'catalog') found
		WHERE ($1 = '' OR strpos(lower(path), lower($1)) > 0)
		  AND ($2 = '' OR label = $2) AND ($3 = '' OR sensitivity = $3)
		  AND ($4 = '' OR status = $4) AND path > $5
		ORDER BY path LIMIT $6`,
		f.Text, f.Label, f.Sensitivity, f.Status, f.After, f.Limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	columns := []Column{}
	for rows.Next() {
		var c Column
		if err := rows.Scan(&c.Path, &c.Label, &c.Sensitivity, &c.Status); err != nil {
			return nil, err
		}
		columns = append(columns, c)
	}
	return columns, rows.Err()
}
