package main

import (
	"encoding/json"
	"fmt"
	"net/url"
	"sort"
	"strings"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/host"
)

const (
	// Navidrome stops any plugin call after 30 s, so each queued task keeps
	// its HTTP calls well under that and leaves retries to the queue.
	generateTimeout  = 25 * time.Second
	generateAttempts = 1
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
	ID     string
	Count  int
	Last   int64
	Recent []int64 // play times within moodRecentWindow, newest first
}

// collectPlays counts the user's scrobbles in the history window, most played first.
func collectPlays(username string, since time.Time) ([]playStat, error) {
	from := since.Unix()
	recentFrom := nowFunc().Add(-moodRecentWindow).Unix()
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
			if s.SubmissionTime >= recentFrom {
				st.Recent = append(st.Recent, s.SubmissionTime)
			}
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

// topPlays is the most played described tracks, for playlist generation.
func topPlays(stats []playStat, described map[string]songDescriptor) []trackPlay {
	plays := make([]trackPlay, 0, maxTopPlays)
	for i, st := range stats {
		if i >= maxTopPlays {
			break
		}
		if d, ok := described[st.ID]; ok {
			last := st.Last
			plays = append(plays, trackPlay{Track: d, Playcount: st.Count, LastPlayed: &last})
		}
	}
	return plays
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
	list, err := ownedPlaylistList(username)
	if err != nil {
		return nil, err
	}
	owned := make(map[string]string, len(list))
	for _, p := range list {
		owned[p.Name] = p.ID
	}
	return owned, nil
}

type ownedPlaylist struct {
	ID      string
	Name    string
	Created time.Time
}

func ownedPlaylistList(username string) ([]ownedPlaylist, error) {
	resp, err := subsonicAs("getPlaylists", url.Values{}, username)
	if err != nil {
		return nil, err
	}
	var body struct {
		Playlist []struct {
			ID      string `json:"id"`
			Name    string `json:"name"`
			Owner   string `json:"owner"`
			Created string `json:"created"`
		} `json:"playlist"`
	}
	if raw, ok := resp["playlists"]; ok {
		if err := json.Unmarshal(raw, &body); err != nil {
			return nil, fmt.Errorf("getPlaylists: %w", err)
		}
	}
	out := make([]ownedPlaylist, 0, len(body.Playlist))
	for _, p := range body.Playlist {
		if strings.EqualFold(p.Owner, username) {
			created, _ := time.Parse(time.RFC3339Nano, p.Created)
			out = append(out, ownedPlaylist{ID: p.ID, Name: p.Name, Created: created})
		}
	}
	return out, nil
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
