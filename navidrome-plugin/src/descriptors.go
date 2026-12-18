package main

import (
	"math"

	"github.com/navidrome/navidrome/plugins/pdk/go/types"
)

// songDescriptor is Nomarr's portable track descriptor (navidrome_v1_if.py SeedTrackDescriptor).
type songDescriptor struct {
	Title         string  `json:"title"`
	Artist        string  `json:"artist"`
	Album         string  `json:"album"`
	AlbumArtist   string  `json:"album_artist"`
	DurationMs    *int    `json:"duration_ms,omitempty"`
	TrackNumber   *int    `json:"track_number,omitempty"`
	DiscNumber    *int    `json:"disc_number,omitempty"`
	Year          *int    `json:"year,omitempty"`
	NomarrFileKey string  `json:"nomarr_file_key,omitempty"`
	Score         float64 `json:"score,omitempty"`
}

func positive(v int32) *int {
	if v <= 0 {
		return nil
	}
	i := int(v)
	return &i
}

// descriptorFromTrack describes a library track for Nomarr.
func descriptorFromTrack(t *types.Track) songDescriptor {
	d := songDescriptor{
		Title:       t.Title,
		Artist:      t.Artist,
		Album:       t.Album,
		AlbumArtist: t.AlbumArtist,
		TrackNumber: positive(t.TrackNumber),
		DiscNumber:  positive(t.DiscNumber),
		Year:        positive(t.Year),
	}
	if t.Duration > 0 {
		ms := int(math.Round(t.Duration * 1000))
		d.DurationMs = &ms
	}
	return d
}

// songRefFromDescriptor turns a Nomarr descriptor into a reference for
// Navidrome's matcher (fuzzy title + artist, ranked by album and duration).
func songRefFromDescriptor(d songDescriptor) types.SongRef {
	ref := types.SongRef{Name: d.Title, Album: d.Album}
	if d.Artist != "" {
		ref.Artist = d.Artist
		ref.Artists = []types.ArtistRef{{Name: d.Artist}}
	} else if d.AlbumArtist != "" {
		ref.Artist = d.AlbumArtist
		ref.Artists = []types.ArtistRef{{Name: d.AlbumArtist}}
	}
	if d.DurationMs != nil && *d.DurationMs > 0 {
		ref.DurationMs = uint32(*d.DurationMs)
		ref.Duration = float32(*d.DurationMs) / 1000
	}
	return ref
}

// matchedIDs returns the ids of matched, present tracks in input order, each once.
func matchedIDs(tracks []*types.Track) (ids []string, unmatched int) {
	seen := make(map[string]bool, len(tracks))
	for _, t := range tracks {
		if t == nil || t.Missing || t.ID == "" {
			unmatched++
			continue
		}
		if seen[t.ID] {
			continue
		}
		seen[t.ID] = true
		ids = append(ids, t.ID)
	}
	return ids, unmatched
}
