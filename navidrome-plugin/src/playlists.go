package main

import (
	"encoding/json"
	"fmt"
	"net/url"
	"sort"
	"strings"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/host"
	"github.com/navidrome/navidrome/plugins/pdk/go/pdk"
	"github.com/navidrome/navidrome/plugins/pdk/go/types"
)

const (
	generateTimeout  = 120 * time.Second
	generateAttempts = 3
	historyWindow    = 365 * 24 * time.Hour
	maxScrobbles     = 50000 // per user per run
	maxTopPlays      = 200   // Nomarr's pp_top_n default
	matchBatch       = 200
)

// trackPlay is one entry of top_plays: a played track and how often.
type trackPlay struct {
	Track      songDescriptor `json:"track"`
	Playcount  int            `json:"playcount"`
	LastPlayed *int64         `json:"last_played,omitempty"`
}

type generateRequest struct {
	UserID            string      `json:"user_id"`
	TopPlays          []trackPlay `json:"top_plays"`
	EnabledTypes      []string    `json:"enabled_types,omitempty"`
	MaxSongs          *int        `json:"max_songs,omitempty"`
	MinSongs          *int        `json:"min_songs,omitempty"`
	MaxGenrePlaylists *int        `json:"max_genre_playlists,omitempty"`
}

type generatedPlaylist struct {
	PlaylistType string           `json:"playlist_type"`
	PlaylistName string           `json:"playlist_name"`
	Songs        []songDescriptor `json:"songs"`
}

type generateResponse struct {
	Status    string              `json:"status"`
	Message   string              `json:"message"`
	Playlists []generatedPlaylist `json:"playlists"`
}

var (
	scrobblesFunc = host.ScrobbleRetrieverGetScrobbles
	subsonicFunc  = host.SubsonicAPICall
	nowFunc       = time.Now
)

// playStat aggregates one track's scrobbles.
type playStat struct {
	ID    string
	Count int
	Last  int64
}

// collectPlays counts the user's scrobbles in the history window, most played first.
func collectPlays(username string, since time.Time) ([]playStat, error) {
	from := since.Unix()
	opts := host.ScrobbleOptions{FromTimestamp: &from, Descending: true, MaxItems: 5000}
	stats := map[string]*playStat{}
	total := 0
	for total < maxScrobbles {
		page, next, err := scrobblesFunc(username, opts)
		if err != nil {
			return nil, fmt.Errorf("reading scrobbles: %w", err)
		}
		for _, s := range page {
			st := stats[s.MediaFileID]
			if st == nil {
				st = &playStat{ID: s.MediaFileID}
				stats[s.MediaFileID] = st
			}
			st.Count++
			if s.SubmissionTime > st.Last {
				st.Last = s.SubmissionTime
			}
		}
		total += len(page)
		if next == nil || len(page) == 0 {
			break
		}
		opts = *next
	}
	out := make([]playStat, 0, len(stats))
	for _, st := range stats {
		out = append(out, *st)
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].Count != out[j].Count {
			return out[i].Count > out[j].Count
		}
		if out[i].Last != out[j].Last {
			return out[i].Last > out[j].Last
		}
		return out[i].ID < out[j].ID
	})
	return out, nil
}

// matchAll runs the matcher in batches, keeping input positions.
func matchAll(refs []types.SongRef, opts host.MatchOptions) ([]*types.Track, error) {
	out := make([]*types.Track, 0, len(refs))
	for start := 0; start < len(refs); start += matchBatch {
		end := min(start+matchBatch, len(refs))
		tracks, err := matchFunc(refs[start:end], opts)
		if err != nil {
			return nil, err
		}
		if len(tracks) != end-start {
			return nil, fmt.Errorf("matcher returned %d results for %d songs", len(tracks), end-start)
		}
		out = append(out, tracks...)
	}
	return out, nil
}

// topPlays turns the most played library tracks into descriptors for Nomarr.
func topPlays(stats []playStat) ([]trackPlay, error) {
	if len(stats) > maxTopPlays {
		stats = stats[:maxTopPlays]
	}
	refs := make([]types.SongRef, len(stats))
	for i, st := range stats {
		refs[i] = types.SongRef{ID: st.ID}
	}
	tracks, err := matchAll(refs, host.MatchOptions{})
	if err != nil {
		return nil, fmt.Errorf("describing played tracks: %w", err)
	}
	plays := make([]trackPlay, 0, len(stats))
	for i, t := range tracks {
		if t == nil || t.ID != stats[i].ID || t.Title == "" {
			continue // deleted since it was played
		}
		last := stats[i].Last
		plays = append(plays, trackPlay{Track: descriptorFromTrack(t), Playcount: stats[i].Count, LastPlayed: &last})
	}
	return plays, nil
}

// subsonicAs calls a Subsonic endpoint as the given user.
func subsonicAs(endpoint string, params url.Values, username string) (map[string]json.RawMessage, error) {
	params.Set("u", username)
	raw, err := subsonicFunc(endpoint + "?" + params.Encode())
	if err != nil {
		return nil, err
	}
	var envelope struct {
		Response map[string]json.RawMessage `json:"subsonic-response"`
	}
	if err := json.Unmarshal([]byte(raw), &envelope); err != nil {
		return nil, fmt.Errorf("%s: decoding response: %w", endpoint, err)
	}
	var status string
	_ = json.Unmarshal(envelope.Response["status"], &status)
	if status != "ok" {
		return nil, fmt.Errorf("%s: %s", endpoint, truncate(envelope.Response["error"], 200))
	}
	return envelope.Response, nil
}

// ownedPlaylists maps playlist name to id for playlists the user owns. Public
// playlists of other users are left out, so they are never overwritten.
func ownedPlaylists(username string) (map[string]string, error) {
	resp, err := subsonicAs("getPlaylists", url.Values{}, username)
	if err != nil {
		return nil, err
	}
	var body struct {
		Playlist []struct {
			ID    string `json:"id"`
			Name  string `json:"name"`
			Owner string `json:"owner"`
		} `json:"playlist"`
	}
	if raw, ok := resp["playlists"]; ok {
		if err := json.Unmarshal(raw, &body); err != nil {
			return nil, fmt.Errorf("getPlaylists: %w", err)
		}
	}
	owned := make(map[string]string, len(body.Playlist))
	for _, p := range body.Playlist {
		if strings.EqualFold(p.Owner, username) {
			owned[p.Name] = p.ID
		}
	}
	return owned, nil
}

// writePlaylist creates the playlist, or replaces the tracks of the user's
// existing playlist with that name.
func writePlaylist(username, name string, ids []string, existing map[string]string) (string, error) {
	params := url.Values{}
	action := "created"
	if id, ok := existing[name]; ok {
		params.Set("playlistId", id)
		action = "updated"
	} else {
		params.Set("name", name)
	}
	for _, id := range ids {
		params.Add("songId", id)
	}
	if _, err := subsonicAs("createPlaylist", params, username); err != nil {
		return "", err
	}
	return action, nil
}

func generateForUser(cfg pluginConfig, user userConfig) error {
	stats, err := collectPlays(user.Username, nowFunc().Add(-historyWindow))
	if err != nil {
		return err
	}
	plays, err := topPlays(stats)
	if err != nil {
		return err
	}
	if len(plays) == 0 {
		logf(pdk.LogInfo, "user %s: no play history in the last year, skipping", user.Username)
		return nil
	}

	var resp generateResponse
	err = postJSON(cfg, "/api/v1/navidrome/playlist/generate", generateRequest{
		UserID:            user.Username,
		TopPlays:          plays,
		EnabledTypes:      user.EnabledTypes,
		MaxSongs:          user.MaxSongs,
		MinSongs:          user.MinSongs,
		MaxGenrePlaylists: user.MaxGenrePlaylists,
	}, &resp, generateTimeout, generateAttempts)
	if err != nil {
		return err
	}
	if resp.Status != "ok" {
		logf(pdk.LogInfo, "user %s: nomarr status %q: %s", user.Username, resp.Status, resp.Message)
		return nil
	}

	existing, err := ownedPlaylists(user.Username)
	if err != nil {
		return fmt.Errorf("listing playlists: %w", err)
	}
	var written, skipped, failed int
	for _, pl := range resp.Playlists {
		name := strings.TrimSpace(pl.PlaylistName)
		if name == "" {
			skipped++
			continue
		}
		refs := make([]types.SongRef, 0, len(pl.Songs))
		for _, d := range pl.Songs {
			if d.Title != "" {
				refs = append(refs, songRefFromDescriptor(d))
			}
		}
		tracks, err := matchAll(refs, host.MatchOptions{Username: user.Username})
		if err != nil {
			logf(pdk.LogError, "user %s, playlist %q: matching failed: %v", user.Username, name, err)
			failed++
			continue
		}
		ids, unmatched := matchedIDs(tracks)
		if len(ids) == 0 {
			logf(pdk.LogWarn, "user %s, playlist %q: none of %d tracks are in this library", user.Username, name, len(refs))
			skipped++
			continue
		}
		action, err := writePlaylist(user.Username, name, ids, existing)
		if err != nil {
			logf(pdk.LogError, "user %s, playlist %q: %v", user.Username, name, err)
			failed++
			continue
		}
		written++
		logf(pdk.LogInfo, "user %s: %s playlist %q with %d tracks (%d not in library)", user.Username, action, name, len(ids), unmatched)
	}
	logf(pdk.LogInfo, "user %s: %d playlists written, %d skipped, %d failed (from %d plays)", user.Username, written, skipped, failed, len(plays))
	if failed > 0 {
		return fmt.Errorf("%d playlists failed", failed)
	}
	return nil
}

// generateAllPlaylists runs playlist generation for every configured user.
// One user's failure does not stop the others.
func generateAllPlaylists() error {
	cfg, err := loadConfig()
	if err != nil {
		logf(pdk.LogError, "playlist generation skipped: %v", err)
		return err
	}
	raw, _ := configFunc("users")
	users, err := parseUsers(raw)
	if err != nil {
		logf(pdk.LogError, "playlist generation skipped: %v", err)
		return err
	}
	if len(users) == 0 {
		logf(pdk.LogWarn, "playlist generation is on but no users are configured")
		return nil
	}
	failedUsers := 0
	for _, u := range users {
		if err := generateForUser(cfg, u); err != nil {
			failedUsers++
			logf(pdk.LogError, "user %s: playlist generation failed: %v", u.Username, err)
		}
	}
	if failedUsers > 0 {
		return fmt.Errorf("playlist generation failed for %d of %d users", failedUsers, len(users))
	}
	return nil
}
