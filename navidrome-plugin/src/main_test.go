package main

// Each test names the requirement it proves. Requirements come from the
// Navidrome 0.64 plugin host contract (plugins/host_*.go at v0.64.2) and the
// Nomarr navidrome v1 API (nomarr/interfaces/api/v1/navidrome_v1_if.py).

import (
	"encoding/json"
	"errors"
	"net/url"
	"strings"
	"testing"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/host"
	"github.com/navidrome/navidrome/plugins/pdk/go/metadata"
	"github.com/navidrome/navidrome/plugins/pdk/go/types"
)

func cfgMap(m map[string]string) configSource {
	return func(k string) (string, bool) { v, ok := m[k]; return v, ok }
}

var baseConfig = map[string]string{
	"nomarr_url": "https://nomarr.example.org/",
}

// fakeKV stands in for Navidrome's plugin KV store.
type fakeKV map[string][]byte

func withKV(t *testing.T, kv fakeKV) {
	oldGet, oldSet := kvGet, kvSet
	kvGet = func(k string) ([]byte, bool, error) { v, ok := kv[k]; return v, ok, nil }
	kvSet = func(k string, v []byte) error { kv[k] = v; return nil }
	t.Cleanup(func() { kvGet, kvSet = oldGet, oldSet })
}

// enrolledKV holds credentials from an earlier enrolment.
func enrolledKV() fakeKV {
	raw, _ := json.Marshal(storedCredentials{Credential: "k-secret", ClientID: "c1", CodeHash: codeHash("old-code"),
		BaseURL: "https://nomarr.example.org"})
	return fakeKV{credentialsKey: raw}
}

// withConfig installs the settings and an already enrolled KV store.
func withConfig(t *testing.T, m map[string]string) {
	old := configFunc
	configFunc = cfgMap(m)
	t.Cleanup(func() { configFunc = old })
	withKV(t, enrolledKV())
}

func enrolledConfig(t *testing.T) pluginConfig {
	withConfig(t, baseConfig)
	cfg, err := loadConfig()
	if err != nil {
		t.Fatal(err)
	}
	return cfg
}

func withSend(t *testing.T, f func(host.HTTPRequest) (*host.HTTPResponse, error)) {
	oldSend, oldSleep := sendFunc, sleepFunc
	sendFunc = f
	sleepFunc = func(time.Duration) {}
	t.Cleanup(func() { sendFunc, sleepFunc = oldSend, oldSleep })
}

func withMatch(t *testing.T, f func([]types.SongRef, host.MatchOptions) ([]*types.Track, error)) {
	old := matchFunc
	matchFunc = f
	t.Cleanup(func() { matchFunc = old })
}

func jsonResp(status int32, v any) *host.HTTPResponse {
	b, _ := json.Marshal(v)
	return &host.HTTPResponse{StatusCode: status, Body: b, Headers: map[string]string{}}
}

// REQ config: a URL that is not absolute http(s) or that carries credentials
// is refused before any request is sent; settings hold no secret fields.
func TestParseConfigRejectsUnsafeSettings(t *testing.T) {
	cases := map[string]map[string]string{
		"no url":       {},
		"relative url": {"nomarr_url": "nomarr:8356"},
		"ftp url":      {"nomarr_url": "ftp://x"},
		"creds in url": {"nomarr_url": "https://u:p@x"},
	}
	for name, m := range cases {
		if _, err := parseConfig(cfgMap(m)); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}
	cfg, err := parseConfig(cfgMap(baseConfig))
	if err != nil || cfg.BaseURL != "https://nomarr.example.org" || cfg.Backbone != defaultBackbone || cfg.APIKey != "" {
		t.Fatalf("valid config: %+v %v", cfg, err)
	}
}

// REQ outside-LAN: when enrolment returned a Cloudflare Access service token it
// is sent with every request, next to the enrolled credential; redirects are not followed.
func TestRequestsCarryBearerAndAccessToken(t *testing.T) {
	cfg := enrolledConfig(t)
	cfg.CFClientID, cfg.CFClientSecret = "cid", "csec"
	var got host.HTTPRequest
	withSend(t, func(r host.HTTPRequest) (*host.HTTPResponse, error) {
		got = r
		return jsonResp(200, map[string]any{}), nil
	})
	var out map[string]any
	if err := postJSON(cfg, "/p", map[string]int{}, &out, time.Second, 1); err != nil {
		t.Fatal(err)
	}
	if got.Headers["Authorization"] != "Bearer k-secret" || got.Headers["CF-Access-Client-Id"] != "cid" ||
		got.Headers["CF-Access-Client-Secret"] != "csec" || !got.NoFollowRedirects || got.URL != "https://nomarr.example.org/p" {
		t.Fatalf("request: %+v", got)
	}
}

// REQ errors: an Access login redirect and a rejected key are reported by
// cause, and the key never appears in the error text.
func TestErrorsNameCauseWithoutLeakingKey(t *testing.T) {
	cfg := enrolledConfig(t)
	cases := []struct {
		status int32
		ctype  string
		want   string
	}{
		{302, "", "Cloudflare Access"},
		{401, "application/json", "enrolment code"}, // Nomarr's own answer
		{401, "text/html", "Access service token"}, // Access without (valid) service token
	}
	for _, c := range cases {
		status, want, ctype := c.status, c.want, c.ctype
		withSend(t, func(host.HTTPRequest) (*host.HTTPResponse, error) {
			return &host.HTTPResponse{StatusCode: status, Headers: map[string]string{
				"Location": "https://x.cloudflareaccess.com/", "Content-Type": ctype, "Cf-Ray": "abc"}}, nil
		})
		err := postJSON(cfg, "/p", 1, &struct{}{}, time.Second, 3)
		if err == nil || !strings.Contains(err.Error(), want) || strings.Contains(err.Error(), "k-secret") {
			t.Errorf("status %d: %v", status, err)
		}
	}
}

// REQ retries: transient failures (transport, 502/503/504/429) are retried up to
// the attempt limit; a 4xx answer is not retried.
func TestRetriesOnlyTransientFailures(t *testing.T) {
	cfg := enrolledConfig(t)
	calls := 0
	withSend(t, func(host.HTTPRequest) (*host.HTTPResponse, error) {
		calls++
		if calls == 1 {
			return nil, errors.New("dial timeout")
		}
		if calls == 2 {
			return jsonResp(503, nil), nil
		}
		return jsonResp(200, map[string]string{"status": "ok"}), nil
	})
	var out map[string]string
	if err := postJSON(cfg, "/p", 1, &out, time.Second, 3); err != nil || calls != 3 {
		t.Fatalf("calls=%d err=%v", calls, err)
	}
	calls = 0
	withSend(t, func(host.HTTPRequest) (*host.HTTPResponse, error) { calls++; return jsonResp(422, nil), nil })
	if err := postJSON(cfg, "/p", 1, &out, time.Second, 3); err == nil || calls != 1 {
		t.Fatalf("422 retried: calls=%d err=%v", calls, err)
	}
}

// REQ instant mix: the seed is described from the library track (album and
// duration included), and Nomarr's answers go back as matcher references
// (name, artist, album, duration) for Navidrome to resolve. No Subsonic calls.
func TestInstantMixDescribesSeedAndReturnsRefs(t *testing.T) {
	withConfig(t, baseConfig)
	withMatch(t, func(refs []types.SongRef, _ host.MatchOptions) ([]*types.Track, error) {
		if len(refs) != 1 || refs[0].ID != "mf1" {
			t.Fatalf("seed lookup: %+v", refs)
		}
		return []*types.Track{{ID: "mf1", Title: "Song", Artist: "Artist", Album: "Album", Duration: 200.4, TrackNumber: 3}}, nil
	})
	var sent similarRequest
	withSend(t, func(r host.HTTPRequest) (*host.HTTPResponse, error) {
		_ = json.Unmarshal(r.Body, &sent)
		dur := 181000
		return jsonResp(200, similarResponse{Songs: []songDescriptor{{Title: "Other", Artist: "B", Album: "C", DurationMs: &dur}, {Title: ""}}}), nil
	})
	resp, err := (&nomarrPlugin{}).GetSimilarSongsByTrack(metadata.SimilarSongsByTrackRequest{ID: "mf1", Name: "Song", Artist: "Artist", Count: 900})
	if err != nil {
		t.Fatal(err)
	}
	if sent.Seed.Album != "Album" || sent.Seed.DurationMs == nil || *sent.Seed.DurationMs != 200400 || sent.Count != 500 || sent.BackboneID != "effnet" {
		t.Fatalf("sent: %+v", sent)
	}
	if len(resp.Songs) != 1 || resp.Songs[0].Name != "Other" || resp.Songs[0].Artists[0].Name != "B" || resp.Songs[0].DurationMs != 181000 {
		t.Fatalf("refs: %+v", resp.Songs)
	}
}

// REQ instant mix fallback: when the seed lookup fails, the request's own
// title/artist still make a usable seed.
func TestInstantMixSeedFallback(t *testing.T) {
	withMatch(t, func([]types.SongRef, host.MatchOptions) ([]*types.Track, error) {
		return nil, errors.New("no library permission")
	})
	d := seedDescriptor(metadata.SimilarSongsByTrackRequest{ID: "x", Name: "T", Artist: "A"})
	if d.Title != "T" || d.Artist != "A" {
		t.Fatalf("%+v", d)
	}
}

// REQ play history: scrobbles in the window are counted per track across
// pages, most played first, ties broken by most recent.
func TestCollectPlaysAggregatesPages(t *testing.T) {
	old := scrobblesFunc
	t.Cleanup(func() { scrobblesFunc = old })
	calls := 0
	scrobblesFunc = func(user string, o host.ScrobbleOptions) ([]host.ScrobbleRef, *host.ScrobbleOptions, error) {
		calls++
		if user != "ann" || o.FromTimestamp == nil {
			t.Fatalf("user=%s opts=%+v", user, o)
		}
		if calls == 1 {
			return []host.ScrobbleRef{{MediaFileID: "a", SubmissionTime: 10}, {MediaFileID: "b", SubmissionTime: 30}}, &host.ScrobbleOptions{FromTimestamp: o.FromTimestamp, Descending: true, Offset: 2}, nil
		}
		return []host.ScrobbleRef{{MediaFileID: "a", SubmissionTime: 20}, {MediaFileID: "c", SubmissionTime: 5}}, nil, nil
	}
	got, err := collectPlays("ann", time.Unix(0, 0))
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 3 || got[0] != (playStat{"a", 2, 20}) || got[1].ID != "b" || got[2].ID != "c" {
		t.Fatalf("%+v", got)
	}
}

// REQ playlists: only the user's own playlists are updated; a same-named
// public playlist of another user is never overwritten.
func TestOwnedPlaylistsIgnoresOtherOwners(t *testing.T) {
	old := subsonicFunc
	t.Cleanup(func() { subsonicFunc = old })
	subsonicFunc = func(uri string) (string, error) {
		u, _ := url.Parse(uri)
		if u.Path != "getPlaylists" || u.Query().Get("u") != "ann" {
			t.Fatalf("uri %s", uri)
		}
		return `{"subsonic-response":{"status":"ok","playlists":{"playlist":[
			{"id":"1","name":"Discovery","owner":"ann"},{"id":"2","name":"Familiar","owner":"bob"}]}}}`, nil
	}
	got, err := ownedPlaylists("ann")
	if err != nil || len(got) != 1 || got["Discovery"] != "1" {
		t.Fatalf("%v %v", got, err)
	}
}

// REQ playlists end to end: history -> descriptors -> Nomarr -> user-scoped
// match -> createPlaylist as that user, updating by id when the user owns one.
func TestGenerateForUserFlow(t *testing.T) {
	cfg := enrolledConfig(t)
	oldS, oldSub := scrobblesFunc, subsonicFunc
	t.Cleanup(func() { scrobblesFunc, subsonicFunc = oldS, oldSub })
	scrobblesFunc = func(string, host.ScrobbleOptions) ([]host.ScrobbleRef, *host.ScrobbleOptions, error) {
		return []host.ScrobbleRef{{MediaFileID: "p1", SubmissionTime: 100}, {MediaFileID: "p1", SubmissionTime: 200}}, nil, nil
	}
	withMatch(t, func(refs []types.SongRef, o host.MatchOptions) ([]*types.Track, error) {
		if o.Username == "" { // describing played tracks
			return []*types.Track{{ID: "p1", Title: "Played", Artist: "A", Album: "X", Duration: 100}}, nil
		}
		if o.Username != "ann" {
			t.Fatalf("scoped match for %q", o.Username)
		}
		return []*types.Track{{ID: "n1"}, nil, {ID: "n1"}}, nil
	})
	var gen generateRequest
	withSend(t, func(r host.HTTPRequest) (*host.HTTPResponse, error) {
		_ = json.Unmarshal(r.Body, &gen)
		return jsonResp(200, generateResponse{Status: "ok", Playlists: []generatedPlaylist{
			{PlaylistName: "Discovery", Songs: []songDescriptor{{Title: "S1", Artist: "A"}, {Title: "S2", Artist: "A"}, {Title: "S1", Artist: "A"}}},
		}}), nil
	})
	var calls []string
	subsonicFunc = func(uri string) (string, error) {
		calls = append(calls, uri)
		if strings.HasPrefix(uri, "getPlaylists") {
			return `{"subsonic-response":{"status":"ok","playlists":{"playlist":[{"id":"9","name":"Discovery","owner":"ann"}]}}}`, nil
		}
		return `{"subsonic-response":{"status":"ok"}}`, nil
	}
	if err := generateForUser(cfg, userConfig{Username: "ann"}); err != nil {
		t.Fatal(err)
	}
	if len(gen.TopPlays) != 1 || gen.TopPlays[0].Playcount != 2 || gen.TopPlays[0].Track.Title != "Played" || *gen.TopPlays[0].LastPlayed != 200 {
		t.Fatalf("top_plays: %+v", gen.TopPlays)
	}
	create, _ := url.Parse(calls[len(calls)-1])
	q := create.Query()
	if create.Path != "createPlaylist" || q.Get("playlistId") != "9" || q.Get("u") != "ann" || len(q["songId"]) != 1 || q.Get("songId") != "n1" {
		t.Fatalf("createPlaylist: %s", calls[len(calls)-1])
	}
}

// REQ playlists: a Subsonic failure envelope is an error, not a silent success.
func TestSubsonicFailureIsError(t *testing.T) {
	old := subsonicFunc
	t.Cleanup(func() { subsonicFunc = old })
	subsonicFunc = func(string) (string, error) {
		return `{"subsonic-response":{"status":"failed","error":{"code":50,"message":"not authorized"}}}`, nil
	}
	if _, err := subsonicAs("createPlaylist", url.Values{}, "ann"); err == nil || !strings.Contains(err.Error(), "not authorized") {
		t.Fatal(err)
	}
}

// REQ users config: blank and duplicate usernames are dropped.
func TestParseUsers(t *testing.T) {
	u, err := parseUsers(`[{"username":" ann "},{"username":""},{"username":"ann"},{"username":"bob","max_songs":20}]`)
	if err != nil || len(u) != 2 || u[0].Username != "ann" || *u[1].MaxSongs != 20 {
		t.Fatalf("%+v %v", u, err)
	}
}

// REQ enrolment: a new code is traded once, without any credential, for a
// client credential and the Access token; both are kept in KV (never in the
// settings) and used on later requests. The same code is not spent twice.
func TestEnrolmentSpendsCodeOnceAndStoresCredentials(t *testing.T) {
	kv := fakeKV{}
	withKV(t, kv)
	old := configFunc
	configFunc = cfgMap(map[string]string{"nomarr_url": "https://nomarr.example.org", "enrolment_code": "code-1"})
	t.Cleanup(func() { configFunc = old })
	var enrolCalls int
	var enrolReq host.HTTPRequest
	withSend(t, func(r host.HTTPRequest) (*host.HTTPResponse, error) {
		if strings.HasSuffix(r.URL, "/api/v1/navidrome/enroll") {
			enrolCalls++
			enrolReq = r
			id, sec := "cid", "csec"
			return jsonResp(200, enrolResponse{ClientID: "c9", Credential: "nmc1.c9.tok", CFClientID: &id, CFClientSecret: &sec}), nil
		}
		return jsonResp(200, map[string]any{}), nil
	})
	for i := 0; i < 2; i++ {
		cfg, err := loadConfig()
		if err != nil {
			t.Fatal(err)
		}
		if cfg.APIKey != "nmc1.c9.tok" || cfg.CFClientID != "cid" || cfg.CFClientSecret != "csec" {
			t.Fatalf("cfg: %+v", cfg)
		}
	}
	if enrolCalls != 1 {
		t.Fatalf("code spent %d times", enrolCalls)
	}
	var body enrolRequest
	_ = json.Unmarshal(enrolReq.Body, &body)
	if body.Code != "code-1" || enrolReq.Headers["Authorization"] != "" || enrolReq.Headers["CF-Access-Client-Id"] != "" {
		t.Fatalf("enrol request: %+v", enrolReq)
	}
	var stored storedCredentials
	if err := json.Unmarshal(kv[credentialsKey], &stored); err != nil || stored.Credential != "nmc1.c9.tok" ||
		strings.Contains(string(kv[credentialsKey]), "code-1") {
		t.Fatalf("stored: %s", kv[credentialsKey])
	}
}

// REQ enrolment: a refused code keeps the earlier credentials in use; with no
// earlier credentials the plugin reports that it is not enrolled.
func TestRefusedEnrolment(t *testing.T) {
	withSend(t, func(host.HTTPRequest) (*host.HTTPResponse, error) {
		return &host.HTTPResponse{StatusCode: 403, Body: []byte(`{"detail":"invalid"}`),
			Headers: map[string]string{"Content-Type": "application/json"}}, nil
	})
	settings := map[string]string{"nomarr_url": "https://nomarr.example.org", "enrolment_code": "spent"}
	withConfig(t, settings)
	cfg, err := loadConfig()
	if err != nil || cfg.APIKey != "k-secret" {
		t.Fatalf("earlier credentials dropped: %+v %v", cfg, err)
	}
	withKV(t, fakeKV{})
	if _, err := loadConfig(); err == nil || !strings.Contains(err.Error(), "refused") {
		t.Fatalf("refused code: %v", err)
	}
	configFunc = cfgMap(baseConfig)
	if _, err := loadConfig(); err == nil || !strings.Contains(err.Error(), "not enrolled") {
		t.Fatalf("no credentials: %v", err)
	}
}
