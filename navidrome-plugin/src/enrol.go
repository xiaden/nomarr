package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/host"
	"github.com/navidrome/navidrome/plugins/pdk/go/pdk"
)

// Enrolment keeps secrets out of the plugin settings, which Navidrome returns
// verbatim to every admin. The admin pastes a one-time code from Nomarr into
// enrolment_code; the plugin trades it once (POST /api/v1/navidrome/enroll)
// for its own credential and, outside the LAN, Nomarr's Cloudflare Access
// token, and keeps both in its KV store, which no Navidrome API exposes.

const (
	credentialsKey = "credentials/v1"
	enrolTimeout   = 30 * time.Second
)

// storedCredentials is what the KV store holds.
type storedCredentials struct {
	Credential     string `json:"credential"`
	ClientID       string `json:"client_id"`
	CFClientID     string `json:"cf_access_client_id,omitempty"`
	CFClientSecret string `json:"cf_access_client_secret,omitempty"`
	CodeHash       string `json:"code_hash"` // which enrolment code produced them
	BaseURL        string `json:"base_url"`
}

type enrolRequest struct {
	Code string `json:"code"`
	Name string `json:"name"`
}

type enrolResponse struct {
	ClientID       string  `json:"client_id"`
	Credential     string  `json:"credential"`
	CFClientID     *string `json:"cf_access_client_id"`
	CFClientSecret *string `json:"cf_access_client_secret"`
}

// KV access; tests swap these.
var (
	kvGet = host.KVStoreGet
	kvSet = host.KVStoreSet
)

func codeHash(code string) string {
	sum := sha256.Sum256([]byte(code))
	return hex.EncodeToString(sum[:])
}

func loadCredentials() (*storedCredentials, error) {
	raw, ok, err := kvGet(credentialsKey)
	if err != nil {
		return nil, fmt.Errorf("reading stored credentials: %w", err)
	}
	if !ok || len(raw) == 0 {
		return nil, nil
	}
	var c storedCredentials
	if err := json.Unmarshal(raw, &c); err != nil || c.Credential == "" {
		return nil, errors.New("stored credentials are unreadable: enter a new enrolment code")
	}
	return &c, nil
}

// enrol spends the code and stores what Nomarr returns.
func enrol(cfg pluginConfig) (*storedCredentials, error) {
	var resp enrolResponse
	// No credentials yet: the request carries only the code. Nomarr's /enroll
	// path is outside Cloudflare Access for exactly this request.
	err := postJSON(cfg, "/api/v1/navidrome/enroll", enrolRequest{Code: cfg.EnrolmentCode, Name: "navidrome"},
		&resp, enrolTimeout, 2)
	if err != nil {
		var ae *apiError
		if errors.As(err, &ae) && ae.Status == 403 && !ae.fromCloudflare {
			return nil, errors.New("enrolment refused: the code is unknown, already used or expired; create a new one in Nomarr")
		}
		return nil, fmt.Errorf("enrolment: %w", err)
	}
	if resp.Credential == "" {
		return nil, errors.New("enrolment: Nomarr returned no credential")
	}
	c := &storedCredentials{
		Credential: resp.Credential,
		ClientID:   resp.ClientID,
		CodeHash:   codeHash(cfg.EnrolmentCode),
		BaseURL:    cfg.BaseURL,
	}
	if resp.CFClientID != nil && resp.CFClientSecret != nil {
		c.CFClientID, c.CFClientSecret = *resp.CFClientID, *resp.CFClientSecret
	}
	raw, _ := json.Marshal(c)
	if err := kvSet(credentialsKey, raw); err != nil {
		return nil, fmt.Errorf("storing credentials: %w", err)
	}
	logf(pdk.LogInfo, "enrolled with Nomarr as client %s (Cloudflare Access token: %t)", c.ClientID, c.CFClientID != "")
	return c, nil
}

// withCredentials attaches stored credentials, enrolling when the settings
// carry a code that has not been spent yet. A refused code leaves earlier
// credentials in use.
func withCredentials(cfg pluginConfig) (pluginConfig, error) {
	stored, err := loadCredentials()
	if err != nil && cfg.EnrolmentCode == "" {
		return cfg, err
	}
	if cfg.EnrolmentCode != "" && (stored == nil || stored.CodeHash != codeHash(cfg.EnrolmentCode)) {
		fresh, enrolErr := enrol(cfg)
		switch {
		case enrolErr == nil:
			stored = fresh
		case stored != nil:
			logf(pdk.LogWarn, "%v; keeping the credentials from the earlier enrolment", enrolErr)
		default:
			return cfg, enrolErr
		}
	}
	if stored == nil {
		return cfg, errors.New("not enrolled: create an enrolment code in Nomarr (Settings → API Keys) and enter it as enrolment_code")
	}
	cfg.APIKey = stored.Credential
	cfg.CFClientID, cfg.CFClientSecret = stored.CFClientID, stored.CFClientSecret
	return cfg, nil
}
