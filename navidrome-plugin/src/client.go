package main

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/host"
)

// apiError is a non-2xx answer from Nomarr (or from whatever sits in front of it).
type apiError struct {
	Status         int32
	Hint           string
	Body           string
	fromCloudflare bool
}

func (e *apiError) Error() string {
	if e.Hint != "" {
		return fmt.Sprintf("HTTP %d (%s): %s", e.Status, e.Hint, e.Body)
	}
	return fmt.Sprintf("HTTP %d: %s", e.Status, e.Body)
}

func (e *apiError) retryable() bool {
	return e.Status == 429 || e.Status == 502 || e.Status == 503 || e.Status == 504
}

// sendFunc is host.HTTPSend; tests swap it.
var sendFunc = host.HTTPSend

// sleepFunc waits between retries; tests swap it.
var sleepFunc = time.Sleep

func requestHeaders(cfg pluginConfig) map[string]string {
	h := map[string]string{
		"Content-Type":  "application/json",
		"Accept":        "application/json",
		"User-Agent":    "nomarr-navidrome-plugin/" + pluginVersion,
	}
	if cfg.APIKey != "" {
		h["Authorization"] = "Bearer " + cfg.APIKey
	}
	if cfg.CFClientID != "" {
		h["CF-Access-Client-Id"] = cfg.CFClientID
		h["CF-Access-Client-Secret"] = cfg.CFClientSecret
	}
	return h
}

func truncate(b []byte, n int) string {
	s := strings.TrimSpace(string(b))
	if len(s) > n {
		return s[:n] + "…"
	}
	return s
}

// classify turns an HTTP response into an error, naming the usual causes.
func classify(resp *host.HTTPResponse) error {
	if resp.StatusCode >= 200 && resp.StatusCode < 300 {
		return nil
	}
	e := &apiError{Status: resp.StatusCode, Body: truncate(resp.Body, 300)}
	switch {
	case resp.StatusCode >= 300 && resp.StatusCode < 400:
		e.Hint = "redirected, most likely to a Cloudflare Access login: set the Access service token or a bypass"
		e.Body = "Location: " + resp.Headers["Location"]
	case (resp.StatusCode == 401 || resp.StatusCode == 403) && !isJSON(resp):
		// Nomarr answers in JSON; an HTML 401/403 comes from Cloudflare.
		e.Hint = "blocked at Cloudflare Access or WAF: check the Access service token"
		e.Body = truncate(resp.Body, 80)
		e.fromCloudflare = true
	case resp.StatusCode == 401 || resp.StatusCode == 403:
		e.Hint = "Nomarr rejected the credential: it may have been revoked; enter a new enrolment code"
	case resp.StatusCode == 404:
		e.Hint = "not found: wrong nomarr_url, or the seed track is not in Nomarr"
	case resp.StatusCode == 422:
		e.Hint = "Nomarr refused the request"
	}
	return e
}

// postJSON sends body to path on Nomarr and decodes the JSON answer into out.
// attempts > 1 retries transport errors and 429/502/503/504 with backoff.
func postJSON(cfg pluginConfig, path string, body, out any, timeout time.Duration, attempts int) error {
	payload, err := json.Marshal(body)
	if err != nil {
		return fmt.Errorf("encoding request: %w", err)
	}
	req := host.HTTPRequest{
		Method:            "POST",
		URL:               cfg.BaseURL + path,
		Headers:           requestHeaders(cfg),
		Body:              payload,
		TimeoutMs:         int32(timeout / time.Millisecond),
		NoFollowRedirects: true,
	}
	var lastErr error
	for attempt := 1; attempt <= attempts; attempt++ {
		if attempt > 1 {
			sleepFunc(time.Duration(attempt-1) * 2 * time.Second)
		}
		resp, err := sendFunc(req)
		if err != nil {
			lastErr = fmt.Errorf("POST %s: %w", path, err)
			continue
		}
		if err := classify(resp); err != nil {
			lastErr = fmt.Errorf("POST %s: %w", path, err)
			if ae, ok := err.(*apiError); ok && ae.retryable() {
				continue
			}
			return lastErr
		}
		if err := json.Unmarshal(resp.Body, out); err != nil {
			return fmt.Errorf("POST %s: decoding response: %w", path, err)
		}
		return nil
	}
	return lastErr
}

func isJSON(resp *host.HTTPResponse) bool {
	for k, v := range resp.Headers {
		if strings.EqualFold(k, "Content-Type") {
			return strings.Contains(strings.ToLower(v), "json")
		}
	}
	return false
}
