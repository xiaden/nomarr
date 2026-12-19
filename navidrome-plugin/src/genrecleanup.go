package main

import (
	"encoding/json"
	"net/url"
	"regexp"
	"strings"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/pdk"
)

// Genre mixes come and go: Nomarr writes one per genre (family) the user
// plays, and a genre can drop out, or be renamed, as it did when per-tag
// mixes became per-family ones. writePlaylist only creates or replaces by
// name, so the plugin deletes the user's genre mixes that Nomarr no longer
// returns. It only ever deletes playlists it can tell it wrote:
//
//   - names it recorded as genre mixes on an earlier run (KV genre-mixes/<user>);
//   - before any record exists, a one-time sweep: owned playlists named
//     "Your … Mix", created since the plugin first wrote playlists.
//
// Mood mixes ("Happy Mix") and every playlist in this run's answer are kept.

const genreMixesKeyPrefix = "genre-mixes/"

// pluginPlaylistsSince is when the plugin first wrote playlists on this
// Navidrome; the one-time sweep ignores anything older.
var pluginPlaylistsSince = time.Date(2026, 12, 17, 0, 0, 0, 0, time.UTC)

var genreMixName = regexp.MustCompile(`^Your .+ Mix$`)

func isGenreType(t string) bool { return strings.HasPrefix(t, "genre_") || t == "genre" }

// cleanupGenreMixes deletes the user's stale genre mixes and records this
// run's set. keep holds every playlist name in this run's answer.
//
// An empty genre set while genre mixes are on is not trusted: it is more
// likely a Nomarr fault than every genre dropping out at once, so nothing is
// deleted or recorded.
func cleanupGenreMixes(username string, enabled bool, genre []string, keep map[string]bool) {
	if enabled && len(genre) == 0 {
		logf(pdk.LogWarn, "user %s: Nomarr returned no genre mixes; keeping the existing ones", username)
		return
	}
	key := genreMixesKeyPrefix + username
	raw, recorded, err := kvGet(key)
	if err != nil {
		logf(pdk.LogWarn, "user %s: reading recorded genre mixes: %v; no cleanup this run", username, err)
		return
	}
	var previous []string
	if recorded {
		_ = json.Unmarshal(raw, &previous)
	}
	owned, err := ownedPlaylistList(username)
	if err != nil {
		logf(pdk.LogWarn, "user %s: listing playlists for genre cleanup: %v", username, err)
		return
	}
	stale := map[string]bool{}
	for _, n := range previous {
		stale[n] = true
	}
	for _, p := range owned {
		gone := stale[p.Name] ||
			(!recorded && genreMixName.MatchString(p.Name) && !p.Created.Before(pluginPlaylistsSince))
		if !gone || keep[p.Name] {
			continue
		}
		if _, err := subsonicAs("deletePlaylist", url.Values{"id": {p.ID}}, username); err != nil {
			logf(pdk.LogWarn, "user %s: deleting old genre mix %q: %v", username, p.Name, err)
			continue
		}
		logf(pdk.LogInfo, "user %s: deleted genre mix %q, which Nomarr no longer returns", username, p.Name)
	}
	if genre == nil {
		genre = []string{}
	}
	out, _ := json.Marshal(genre)
	if err := kvSet(key, out); err != nil {
		logf(pdk.LogWarn, "user %s: recording genre mixes: %v", username, err)
	}
}
