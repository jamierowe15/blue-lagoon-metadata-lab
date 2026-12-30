// SPDX-License-Identifier: MIT

package api

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"regexp"
	"sort"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/client"
	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/store"
)

var (
	sourceName = regexp.MustCompile(`^[a-z][a-z0-9-]{1,62}$`)
	email      = regexp.MustCompile(`^[^@\s]+@[^@\s]+\.[^@\s]+$`)
	envName    = regexp.MustCompile(`^[A-Z][A-Z0-9_]*$`)
	urlSecret  = regexp.MustCompile(`://[^/\s]*:[^/\s]*@`)
)

// settings lists what each source type needs. A setting ending in _env must
// hold the name of an environment variable, never the secret itself.
var settings = map[string][]string{
	"sqlite":     {"location"},
	"csv":        {"location"},
	"postgres":   {"dsn_env"},
	"databricks": {"host_env", "token_env", "warehouse_env", "schema"},
	"azureblob":  {"account_env", "container"},
}

type column struct {
	Name        string   `json:"name"`
	DataType    string   `json:"data_type"`
	Nullable    bool     `json:"nullable"`
	Label       *string  `json:"label"`
	Sensitivity string   `json:"sensitivity"`
	Score       float64  `json:"score"`
	Status      string   `json:"status"`
	Evidence    []string `json:"evidence"`
}

type catalog struct {
	Tables []struct {
		Name     string   `json:"name"`
		RowCount int64    `json:"row_count"`
		Columns  []column `json:"columns"`
	} `json:"tables"`
}

type lineage struct {
	Edges []struct {
		From string `json:"from"`
		To   string `json:"to"`
	} `json:"edges"`
}

// strict refuses fields it does not know. That is what stops a scanner bug
// from sending sampled values into the catalogue.
func strict(raw []byte, into any) error {
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(into); err != nil {
		return err
	}
	if decoder.Decode(&struct{}{}) != io.EOF {
		return errors.New("only one JSON document is allowed")
	}
	return nil
}

func checkSource(name string, raw []byte) error {
	var s client.Source
	if err := strict(raw, &s); err != nil {
		return err
	}
	required, known := settings[s.Type]
	switch {
	case s.Name != name:
		return errors.New("the name in the body and the address differ")
	case !sourceName.MatchString(s.Name):
		return errors.New("name must be lowercase letters, digits and dashes")
	case !email.MatchString(s.Owner):
		return errors.New("owner must be an email address")
	case s.Domain == "":
		return errors.New("domain is required")
	case !known:
		return fmt.Errorf("type %q is not supported", s.Type)
	}
	allowed := map[string]bool{}
	for _, key := range required {
		allowed[key] = true
		if s.Settings[key] == "" {
			return fmt.Errorf("type %q needs the setting %q", s.Type, key)
		}
	}
	for key, value := range s.Settings {
		switch {
		case !allowed[key]:
			return fmt.Errorf("unknown setting %q", key)
		case len(key) > 4 && key[len(key)-4:] == "_env" && !envName.MatchString(value):
			return fmt.Errorf("%s must be the name of an environment variable", key)
		case urlSecret.MatchString(value):
			return fmt.Errorf("%s contains a password", key)
		}
	}
	return nil
}

func checkTerm(name string, raw []byte) error {
	var t client.Term
	if err := strict(raw, &t); err != nil {
		return err
	}
	if t.Name != name || t.Definition == "" {
		return errors.New("a term needs a definition and a name that matches the address")
	}
	return nil
}

func checkCatalog(_ string, raw []byte) error {
	var c catalog
	if err := strict(raw, &c); err != nil {
		return err
	}
	for _, table := range c.Tables {
		for _, col := range table.Columns {
			switch col.Sensitivity {
			case "Internal", "Confidential", "Restricted":
			default:
				return fmt.Errorf("%s.%s has unknown sensitivity %q", table.Name, col.Name, col.Sensitivity)
			}
			switch col.Status {
			case "none", "review", "tagged", "decided":
			default:
				return fmt.Errorf("%s.%s has unknown status %q", table.Name, col.Name, col.Status)
			}
		}
	}
	return nil
}

func checkLineage(_ string, raw []byte) error {
	var l lineage
	if err := strict(raw, &l); err != nil {
		return err
	}
	for _, edge := range l.Edges {
		if edge.From == "" || edge.To == "" {
			return errors.New("every edge needs from and to")
		}
	}
	return nil
}

// diffCatalog finds what changed in a source since its last scan.
func diffCatalog(source string) store.Diff {
	return func(oldRaw, newRaw json.RawMessage) ([]store.Change, error) {
		if oldRaw == nil {
			return nil, nil
		}
		before, err := index(source, oldRaw)
		if err != nil {
			return nil, err
		}
		after, err := index(source, newRaw)
		if err != nil {
			return nil, err
		}
		changes := []store.Change{}
		add := func(path, kind, from, to string) {
			if from != to {
				changes = append(changes, store.Change{Path: path, Change: kind, Before: from, After: to})
			}
		}
		for path, now := range after {
			was, existed := before[path]
			if !existed {
				add(path, "column_added", "", now.DataType)
				continue
			}
			add(path, "type_changed", was.DataType, now.DataType)
			add(path, "label_changed", text(was.Label), text(now.Label))
			add(path, "sensitivity_changed", was.Sensitivity, now.Sensitivity)
		}
		for path, was := range before {
			if _, still := after[path]; !still {
				add(path, "column_removed", was.DataType, "")
			}
		}
		sort.Slice(changes, func(i, j int) bool {
			return changes[i].Path+changes[i].Change < changes[j].Path+changes[j].Change
		})
		return changes, nil
	}
}

func index(source string, raw json.RawMessage) (map[string]column, error) {
	var c catalog
	if err := json.Unmarshal(raw, &c); err != nil {
		return nil, err
	}
	columns := map[string]column{}
	for _, table := range c.Tables {
		for _, col := range table.Columns {
			columns[source+"."+table.Name+"."+col.Name] = col
		}
	}
	return columns, nil
}

func text(value *string) string {
	if value == nil {
		return ""
	}
	return *value
}
