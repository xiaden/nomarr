package main

import (
	"errors"
	"fmt"
	"time"

	"github.com/navidrome/navidrome/plugins/pdk/go/host"
	"github.com/navidrome/navidrome/plugins/pdk/go/metadata"
	"github.com/navidrome/navidrome/plugins/pdk/go/pdk"
	"github.com/navidrome/navidrome/plugins/pdk/go/types"
)

// Instant Mix is interactive: one attempt, then Navidrome falls back to its
// other agents. 30 s covers Nomarr's first search after a restart (~17 s).
const similarTimeout = 30 * time.Second

type similarRequest struct {
	Seed       songDescriptor `json:"seed"`
	Count      int32          `json:"count"`
	BackboneID string         `json:"backbone_id"`
}

type similarResponse struct {
	Songs []songDescriptor `json:"songs"`
}

var matchFunc = host.MatcherMatchSongs

// seedDescriptor describes the seed track. The matcher's direct ID lookup gives
// album, duration and track numbers; the request's name/artist are the fallback.
func seedDescriptor(req metadata.SimilarSongsByTrackRequest) songDescriptor {
	tracks, err := matchFunc([]types.SongRef{{ID: req.ID, Name: req.Name, Artist: req.Artist}}, host.MatchOptions{})
	if err == nil && len(tracks) == 1 && tracks[0] != nil && tracks[0].ID == req.ID {
		return descriptorFromTrack(tracks[0])
	}
	if err != nil {
		logf(pdk.LogDebug, "seed lookup for %s failed, using request metadata: %v", req.ID, err)
	}
	return songDescriptor{Title: req.Name, Artist: req.Artist}
}

// GetSimilarSongsByTrack asks Nomarr for acoustically similar tracks. The
// returned references are matched to library tracks by Navidrome itself.
func (p *nomarrPlugin) GetSimilarSongsByTrack(req metadata.SimilarSongsByTrackRequest) (*metadata.SimilarSongsResponse, error) {
	cfg, err := loadConfig()
	if err != nil {
		logf(pdk.LogWarn, "instant mix disabled: %v", err)
		return nil, err
	}
	count := req.Count
	if count <= 0 {
		count = 50
	}
	if count > 500 {
		count = 500
	}
	seed := seedDescriptor(req)
	if seed.Title == "" || seed.Artist == "" {
		return nil, errors.New("seed track has no title or artist")
	}

	var resp similarResponse
	err = postJSON(cfg, "/api/v1/navidrome/similar-track",
		similarRequest{Seed: seed, Count: count, BackboneID: cfg.Backbone},
		&resp, similarTimeout, 1)
	if err != nil {
		logf(pdk.LogWarn, "similar-track for %q by %q: %v", seed.Title, seed.Artist, err)
		return nil, err
	}

	songs := make([]types.SongRef, 0, len(resp.Songs))
	for _, d := range resp.Songs {
		if d.Title == "" {
			continue
		}
		songs = append(songs, songRefFromDescriptor(d))
	}
	logf(pdk.LogInfo, "similar-track for %q by %q: %d suggestions", seed.Title, seed.Artist, len(songs))
	if len(songs) == 0 {
		return nil, fmt.Errorf("nomarr returned no similar tracks")
	}
	return &metadata.SimilarSongsResponse{Songs: songs}, nil
}
