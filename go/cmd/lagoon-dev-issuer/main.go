// SPDX-License-Identifier: MIT

// Command lagoon-dev-issuer hands out test tokens on this machine only.
// It replaces GitHub's sign-in service when the lab runs outside GitHub.
package main

import (
	"fmt"
	"log"
	"net/http"

	"github.com/jamierowe15/blue-lagoon-metadata-lab/go/internal/devissuer"
)

func main() {
	const address = "127.0.0.1:8099"
	issuer, err := devissuer.New("http://" + address)
	if err != nil {
		log.Fatal(err)
	}
	http.HandleFunc("/jwks", func(w http.ResponseWriter, _ *http.Request) { w.Write(issuer.JWKS()) })
	http.HandleFunc("/token", func(w http.ResponseWriter, r *http.Request) {
		claims := map[string]any{}
		for name := range r.URL.Query() {
			if name != "audience" {
				claims[name] = r.URL.Query().Get(name)
			}
		}
		// Same reply shape as GitHub's token service.
		fmt.Fprintf(w, `{"value":%q}`, issuer.Token(r.URL.Query().Get("audience"), claims))
	})
	log.Fatal(http.ListenAndServe(address, nil))
}
