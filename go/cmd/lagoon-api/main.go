// SPDX-License-Identifier: MIT

// Command lagoon-api runs the catalogue API.
package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/api"
	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/auth"
	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/store"
)

func main() {
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))
	if err := run(log); err != nil {
		log.Error("stopped", "error", err.Error())
		os.Exit(1)
	}
}

func run(log *slog.Logger) error {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	policy, err := auth.LoadPolicy(setting("LAGOON_ACCESS_FILE", "onboarding/access.json"))
	if err != nil {
		return err
	}
	db, err := connect(ctx, log, os.Getenv("LAGOON_DB_DSN"))
	if err != nil {
		return err
	}

	server := &http.Server{
		Addr:              setting("LAGOON_ADDRESS", ":8443"),
		Handler:           api.New(db, auth.NewVerifier(policy), log).Handler(),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       30 * time.Second,
		WriteTimeout:      30 * time.Second,
	}
	failed := make(chan error, 1)
	go func() {
		// TLS is not optional: tokens must never travel in plain text.
		failed <- server.ListenAndServeTLS(os.Getenv("LAGOON_TLS_CERT"), os.Getenv("LAGOON_TLS_KEY"))
	}()
	log.Info("listening", "address", server.Addr)

	select {
	case err := <-failed:
		return err
	case <-ctx.Done():
	}
	// Let requests in progress finish, so a rolling update drops nothing.
	time.Sleep(drain())
	shutdown, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := server.Shutdown(shutdown); err != nil && !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	log.Info("stopped cleanly")
	return nil
}

// connect waits for the database, which may start later than the API.
func connect(ctx context.Context, log *slog.Logger, dsn string) (*store.Store, error) {
	if dsn == "" {
		return nil, errors.New("LAGOON_DB_DSN is not set")
	}
	var err error
	for range 30 {
		var db *store.Store
		if db, err = store.Open(ctx, dsn); err == nil {
			return db, nil
		}
		log.Info("waiting for the database")
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-time.After(2 * time.Second):
		}
	}
	return nil, err
}

// drain is how long to keep answering after a stop signal, while Kubernetes
// takes this copy out of its list.
func drain() time.Duration {
	wait, err := time.ParseDuration(setting("LAGOON_DRAIN", "0s"))
	if err != nil {
		return 0
	}
	return wait
}

func setting(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}
