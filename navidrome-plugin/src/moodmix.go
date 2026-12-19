package main

import (
	"errors"
	"strings"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/pdk"
)

// Mood mixes: Navidrome has no UI hook for plugins, so each mood arrives as a
// playlist ("Happy Mix", ...) written during the scheduled run. Nomarr's
// POST /api/v1/navidrome/mood-mix returns songs carrying the mood, ranked by
// how close their kind of that mood is to the seed's.

var allMoods = []string{"happy", "sad", "aggressive", "relaxed", "party", "danceable"}

const (
	moodTimeout      = 20 * time.Second
	moodSeedPool     = 10 // seeds rotate nightly through the user's most played
	moodSeedTries    = 5  // seeds tried when Nomarr does not know one (404)
	defaultMoodSongs = 50
	maxMoodSongs     = 100 // Nomarr's limit
)

type moodRequest struct {
	Seed    *songDescriptor `json:"seed,omitempty"`
	History []historyEntry  `json:"history,omitempty"`
	Now     int64           `json:"now,omitempty"`
	Mood    string          `json:"mood"`
	Count   int             `json:"count"`
}

// historyEntry is one played track for mood seeding: Nomarr picks the plays
// that carry the mood, weights recent ones (PlayTimes, last four weeks) and
// falls back to the year's Playcount (see the README).
type historyEntry struct {
	Track     songDescriptor `json:"track"`
	PlayTimes []int64        `json:"play_times"`
	Playcount int            `json:"playcount"`
}

type moodResponse struct {
	Songs      []songDescriptor `json:"songs"`
	Seed       *songDescriptor  `json:"seed,omitempty"`
	WindowDays *int             `json:"window_days,omitempty"`
}

// moodRecentWindow is how far back play times go: Nomarr widens a week at a
// time up to four weeks before falling back to the year.
const moodRecentWindow = 28 * 24 * time.Hour

// moodHistory lists every recently played track plus the most played of the
// year, with their play times and counts.
func moodHistory(stats []playStat, described map[string]songDescriptor) []historyEntry {
	out := make([]historyEntry, 0, maxTopPlays)
	for i, st := range stats {
		if i >= maxTopPlays && len(st.Recent) == 0 {
			continue
		}
		d, ok := described[st.ID]
		if !ok {
			continue
		}
		times := st.Recent
		if times == nil {
			times = []int64{}
		}
		out = append(out, historyEntry{Track: d, PlayTimes: times, Playcount: st.Count})
	}
	return out
}

func moodPlaylistName(mood string) string {
	return strings.ToUpper(mood[:1]) + mood[1:] + " Mix"
}

// userMoods is the user's moods: all when unset, none for an empty list.
func userMoods(u userConfig) []string {
	if u.Moods == nil {
		return allMoods
	}
	out := make([]string, 0, len(u.Moods))
	for _, m := range u.Moods {
		m = strings.ToLower(strings.TrimSpace(m))
		known := false
		for _, a := range allMoods {
			known = known || a == m
		}
		if !known {
			logf(pdk.LogWarn, "user %s: unknown mood %q ignored", u.Username, m)
			continue
		}
		out = append(out, m)
	}
	return out
}

func isNomarrNotFound(err error) bool {
	var ae *apiError
	return errors.As(err, &ae) && ae.Status == 404 && !ae.fromCloudflare
}

// moodMix asks Nomarr for the mood's songs, seeded from the user's play
// history. found is false when nothing in the history carries the mood (404).
func moodMix(cfg pluginConfig, user userConfig, mood string, history []historyEntry) (songs []songDescriptor, found bool, err error) {
	count := defaultMoodSongs
	if user.MaxSongs != nil && *user.MaxSongs > 0 {
		count = min(*user.MaxSongs, maxMoodSongs)
	}
	var resp moodResponse
	err = postJSON(cfg, "/api/v1/navidrome/mood-mix",
		moodRequest{History: history, Now: nowFunc().Unix(), Mood: mood, Count: count}, &resp, moodTimeout, 1)
	if isNomarrNotFound(err) {
		return nil, false, nil
	}
	if err != nil {
		return nil, false, err
	}
	if resp.Seed != nil && resp.WindowDays != nil {
		logf(pdk.LogInfo, "user %s, %s: seeded from %q by %s (%d days)", user.Username, moodPlaylistName(mood),
			resp.Seed.Title, resp.Seed.Artist, *resp.WindowDays)
	}
	return resp.Songs, true, nil
}
