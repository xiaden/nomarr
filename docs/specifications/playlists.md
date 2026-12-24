# Playlists and Navidrome

[All specifications](README.md)

<a id="20261224-111040-is-not-leaves-out-every-song-that-carries-the-value"></a>

## "Is not" leaves out every song that carries the value

Intent `20261224-111040-is-not-leaves-out-every-song-that-carries-the-value`, version 1

A negated condition in a smart playlist leaves out every song that carries a matching value, even when it carries other values too.

Serves:

- [User smart-playlist queries are parsed as bounded, literal input](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_filter_engine_wf.py`

<a id="20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts"></a>

## A Deezer short link is resolved only through Deezer hosts

Specification `20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts`, version 2

A playlist link counts as a Deezer short link only when its host is exactly link.deezer.com; a URL that merely contains that text is refused. Resolving a short link follows each redirect by hand over HTTPS, and every hop must be deezer.com or a subdomain of it, with no credentials or port. A hop outside Deezer, more redirects than DEEZER_MAX_REDIRECTS (a constant in nomarr/helpers/constants/playlist_import.py), or an end URL without a numeric playlist id is refused.

Serves:

- [Nomarr only contacts fixed known hosts or the hosts the admin configured](requirements.md#20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured)

Proven by:

- `tests/unit/components/playlist_import/test_deezer_fetcher_hosts.py`
- `tests/unit/components/playlist_import/test_url_parser_ssrf.py`

<a id="20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed"></a>

## A generated playlist or mix lists each song once and leaves out its seed

Intent `20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed`, version 1

Library copies of one song count as one and the best-ranked copy is listed. The seed and its copies are left out of the result.

Served by:

- [Mood mixes rank mood carriers by the similarity of their mood-head contribution medoids](playlists.md#20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr)
- [A trial offers one seed and two playlists, one built by each method](research.md#20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden)
- [A compared playlist is the best-ranked songs with no per-artist cap](research.md#20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without)
- [Duel picks are each method's outlier or best song outside the other's top](research.md#20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to)
- [A song path lists each recording once with its start and end in place, and spreads artists](playlists.md#20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an)
- [Song alchemy steers a target vector toward added songs and away from subtracted songs](playlists.md#20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub)
- [A mood mix without a seed song draws at random from the songs whose mood is strongest](playlists.md#20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/navidrome/test_generate_static_playlist_wf.py`

<a id="20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list"></a>

## A generated playlist spreads each artist across the list

Intent `20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list`, version 1

An artist's later songs move down the list; every song stays, and songs without an artist keep their place.

Served by:

- [Mood mixes rank mood carriers by the similarity of their mood-head contribution medoids](playlists.md#20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr)
- [Artist re-ranking pushes each artist's next song back by a step in rank](playlists.md#20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank)
- [A song path lists each recording once with its start and end in place, and spreads artists](playlists.md#20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an)
- [Song alchemy steers a target vector toward added songs and away from subtracted songs](playlists.md#20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub)
- [A mood mix without a seed song draws at random from the songs whose mood is strongest](playlists.md#20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`

<a id="20261221-073412-a-misconfigured-navidrome-api-user-answers-422-instead-of-empty-playlist"></a>

## A misconfigured Navidrome API user answers 422

Specification `20261221-073412-a-misconfigured-navidrome-api-user-answers-422-instead-of-empty-playlist`, version 2

A misconfigured result or MisconfiguredError (the Navidrome API user is not configured) answers 422 with {status: misconfigured, message}.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`

<a id="20261221-073412-a-mood-mix-for-an-unknown-mood-is-refused"></a>

## A mood mix for an unknown mood is refused

Specification `20261221-073412-a-mood-mix-for-an-unknown-mood-is-refused`, version 2

A mood mix for an unknown mood is refused (ValueError "Unknown mood"; HTTP 422 at the API).

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)

Proven by:

- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261221-073412-a-mood-mix-requested-before-the-mood-index-is-built-answers-503"></a>

## A mood mix requested before the mood index is built answers 503

Specification `20261221-073412-a-mood-mix-requested-before-the-mood-index-is-built-answers-503`, version 2

A mood mix requested before the mood index is built (MoodMixUnavailableError, "not built") is answered 503 with a reason.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Proven by:

- `tests/unit/facades/test_mood_mix.py`
- `tests/unit/interfaces/web/test_mood_mix_if.py`

<a id="20261221-073412-a-mood-mix-whose-seed-song-is-absent-from-the-mood-index-is-refused"></a>

## A mood mix whose seed song is absent from the mood index is refused

Specification `20261221-073412-a-mood-mix-whose-seed-song-is-absent-from-the-mood-index-is-refused`, version 2

A seed song absent from the mood index is refused (MoodMixSeedError; 404 at the API).

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)

Proven by:

- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood"></a>

## A mood mix without a seed song draws at random from the songs whose mood is strongest

Specification `20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood`, version 1

The web mood mix call takes a seed song or none. Without one it returns songs that carry the mood: a random draw from its strict tier first, then from the regular tier when the strict one does not fill the mix, so making the mix again gives other songs. It needs no index, and each song's score is empty because no closeness was measured. Library copies of one song appear once, artists are spread by the shared artist-repeat rule, and confirmed seasonal songs are left out unless the request includes them.

Serves:

- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `ui/src/areas/playlists/MakeMix.test.tsx`
- `ui/src/areas/playlists/mixForm.test.ts`

<a id="20261223-055921-a-path-or-alchemy-request-on-a-46-000-song-library-answers-in-under-a-se"></a>

## A path or alchemy request on a 46,000-song library answers in under a second

Specification `20261223-055921-a-path-or-alchemy-request-on-a-46-000-song-library-answers-in-under-a-se`, version 1

A song path of 50 songs and a song alchemy request for 100 songs each complete in under one second of server time on a library of 46,000 songs per backbone, reading the vector index without scanning the library.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space, interactively](requirements.md#20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/characterization/test_song_mix_requests_pg.py`

<a id="20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag"></a>

## A person's season decision beats other sources when removed copies disagree

Specification `20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag`, version 1

When removed copies disagree about a season, a mark the user set beats one from another source, and after that a confirmation beats a rejection.

Serves:

- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`

<a id="20261221-061020-a-personal-taste-profile-is-a-bounded-set-of-recency-weighted-l2-normali"></a>

## A personal taste profile is a bounded set of recency-weighted, L2-normalized genre centroids built from the user's played tracks

Specification `20261221-061020-a-personal-taste-profile-is-a-bounded-set-of-recency-weighted-l2-normali`, version 2

A taste profile is built from play history supplied by the caller. Each play is weighted by log(1+playcount) times an exponential decay on days since last play. Tracks are grouped by genre tag; a genre becomes a cluster only when at least three of its tracks have a stored vector. Each cluster is the weighted average of its tracks' vectors, scaled to unit length. Tracks with no genre tag form one "untagged" cluster under the same three-track minimum. Clusters are sorted by total weight and capped at a configured maximum.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/components/navidrome/test_taste_profile_comp.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query"></a>

## A play-history request resolves all its descriptors with one title query

Specification `20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query`, version 2

A play-history request resolves all its descriptors with one title query, in input order, so the plugin call stays inside Navidrome's 30 s limit.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/navidrome/test_descriptor_match_comp.py`

<a id="20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or"></a>

## A playlist file is saved only into an existing library root, and whole or not at all

Specification `20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or`, version 1

Saving an M3U file needs the library root to exist and hold something, so an unmounted share is refused rather than created. The output folder resolves inside that root, and the file is replaced atomically.

Serves:

- [Every library file access stays inside a configured library root, checked on the canonical path](requirements.md#20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked)

Proven by:

- `tests/unit/components/navidrome/test_m3u_comp.py`

<a id="20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un"></a>

## A playlist request's plays resolve to songs in request order and report the ones that match none

Specification `20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un`, version 6

A personal-playlist request from the Navidrome plugin names one playlist type and carries a bounded number of plays (PLAYLIST_TOP_PLAYS in nomarr/helpers/constants), most played first, each played at least once: the played track's title, artist, album, album artist, duration and track and disc number, its play count and its last play time. Nomarr resolves the plays to songs in one batch, keeping their order, and reports plays that match no song as missing_songs in the response (0 included). Every resolved play shapes the taste profile and counts as already played (familiar, left out of discovery), in the same rank order. A request with any other field, a play count below 1, more plays than the bound, or a genre-playlist limit on a non-genre type is refused (422).

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Every operation that changes data reports what it changed](requirements.md#20261221-173300-every-operation-that-changes-data-reports-what-it-changed)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r"></a>

## A playlist track's recording ID matches the library song with the same recording ID as an exact match first

Specification `20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r`, version 1

match_track tries, in order: the track's MusicBrainz recording ID against each library song's (case-insensitive, status exact_recording, confidence 1.0), then ISRC, exact title and artist, and fuzzy. A track without a recording ID, or whose ID no song carries, falls through to the existing rules unchanged. exact_recording counts as an exact match in the totals and goes into the M3U.

Serves:

- [Imported playlists match library songs on canonical song data in any file format](playlists.md#20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil)
- [Playlist import tries a track's MusicBrainz recording ID before any other match](playlists.md#20261223-054046-playlist-import-tries-a-track-s-musicbrainz-recording-id-before-any-othe)

Proven by:

- `tests/unit/components/playlist_import/test_track_matcher_comp.py`

<a id="20261224-111054-a-result-list-says-what-it-was-made-from"></a>

## A result list says what it was made from

Intent `20261224-111054-a-result-list-says-what-it-was-made-from`, version 1

A list stays labelled with the search or form that made it, and says so when that has changed since.

Serves:

- [The UI shows only the result for the current inputs](interface.md#20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs)

Proven by:

- `ui/src/areas/explore/TextSearch.test.tsx`
- `ui/src/areas/playlists/MakeMix.test.tsx`

<a id="20261224-111039-a-season-mark-a-person-made-is-never-erased-by-a-later-seasonal-scan"></a>

## A season mark a person made is never erased by a later seasonal scan

Intent `20261224-111039-a-season-mark-a-person-made-is-never-erased-by-a-later-seasonal-scan`, version 1

A seasonal scan replaces only the suggestions it made itself. A mark a person made stays, also after they sent it back to review.

Serves:

- [A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first](requirements.md#20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`

<a id="20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song"></a>

## A seed descriptor resolves deterministically to one library song

Specification `20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song`, version 3

A portable track descriptor resolves to one opaque locator token. Candidates are library songs with the same title ignoring case (the artist tag when the descriptor has no title); they are narrowed in widening steps (title, artist, album and duration within a small tolerance; then title, album, album artist, track and disc; then title, artist and duration; then title and artist), and the first step with a match wins. Several library copies matching at the same step resolve to one copy (closest duration, then lowest path) instead of failing. A descriptor with no candidate, or whose candidates cannot be projected, is answered descriptor_unresolved.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/unit/components/navidrome/test_descriptor_match_comp.py`

<a id="20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha"></a>

## A similar-tracks request is refused when the seed does not resolve or has no stored vector

Specification `20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha`, version 2

A similar-tracks request is refused when the seed descriptor does not resolve to a library song ("Seed descriptor could not be resolved", 404 at the API) or the seed has no stored vector ("No vector embedding found", 404 with guidance).

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_vectors_if.py`
- `tests/unit/services/domain/test_vector_search_svc.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`

<a id="20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an"></a>

## A song path lists each recording once with its start and end in place, and spreads artists

Specification `20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an`, version 1

A song path lists each recording once: the start song is first and the end song last, no song and no library copy of one (same normalized title and artist) appears twice, and each artist's repeat is pushed back by the shared artist re-ranking step for the path's length (the share is the same Settings value as every other generated playlist). Its length is between 3 and the static-playlist maximum and defaults to a constant when not given.

Serves:

- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_path_comp.py`

<a id="20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-"></a>

## A song path or alchemy mix is refused when its songs, backbone or length cannot be used

Specification `20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-`, version 1

A song path is refused when the start and end are the same recording, when the length is outside its bounds, when either song has no stored vector for the backbone, or when the backbone is unknown or has no vector index. Song alchemy is refused when nothing is added, when a weight is outside its range, when more songs are added or subtracted than the constant allows, when an input has no stored vector, or when the added and subtracted songs cancel out to no direction.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space, interactively](requirements.md#20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_alchemy_comp.py`
- `tests/unit/components/ml/vectors/test_song_mix_edge_cases.py`
- `tests/unit/components/ml/vectors/test_song_mix_hot_seeds.py`
- `tests/unit/facades/test_song_mix.py`
- `tests/unit/interfaces/web/test_song_mix_if.py`
- `ui/src/areas/playlists/MakeMix.test.tsx`
- `ui/src/areas/playlists/mixForm.test.ts`
- `ui/src/lib/songMix.test.ts`

<a id="20261221-073412-a-vector-search-for-a-backbone-with-no-vector-index-answers-503"></a>

## A vector search for a backbone with no vector index answers 503

Specification `20261221-073412-a-vector-search-for-a-backbone-with-no-vector-index-answers-503`, version 2

A vector search for a backbone with no vector index is answered 503 with a reason.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Proven by:

- `tests/unit/interfaces/web/test_vectors_if.py`

<a id="20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank"></a>

## Artist re-ranking pushes each artist's next song back by a step in rank

Specification `20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank`, version 4

The shared artist re-ranking pushes each artist's next song back by a step in rank (second song at rank+step, third at rank+2*step), ties going to the lower original rank; nothing is dropped, so one artist alone still fills the list; step 0 keeps pure rank order; songs without an artist are never pushed back. The default step is a share of the list length (a constant in nomarr/helpers/constants), rounded, minimum 1 while on; a share of 0 turns it off, adjustable in Settings.

Serves:

- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/unit/components/navidrome/test_artist_rerank_comp.py`

<a id="20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se"></a>

## Confirmed songs of a kept-out season are left out of every list that is not their season's own mix, applied in one place per route

Specification `20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se`, version 2

Which seasons are kept out is the setting seasonal_kept_out. The vector search takes a SeasonalFilter with seasons: 'exclude' leaves out songs confirmed for one of them; 'only' returns songs confirmed for them, ranked exactly. Instant Mix (similar-track), song path and song alchemy exclude unless a seed song is itself confirmed for a kept-out season or seasonal_songs is 'include'. Genre and other personal playlists search with the filter. Mood mixes subtract those songs from the carrier set (and from history seeds). Plays of those songs are dropped from the taste profile unless the request is the seasonal mix or seasonal_songs is 'include'. Songs confirmed for a season that is not kept out are treated as ordinary songs everywhere. Suggested and rejected marks never exclude anything.

Serves:

- [A holiday's songs appear in that holiday's mix, and the user says for each holiday whether they also stay out of everyday mixes](requirements.md#20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/characterization/test_song_mix_requests_pg.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/navidrome/test_seasonal_generation.py`

<a id="20261224-080632-each-season-has-a-switch-in-curate-that-says-whether-its-confirmed-songs"></a>

## Each season has a switch in Curate that says whether its confirmed songs stay out of everyday mixes

Specification `20261224-080632-each-season-has-a-switch-in-curate-that-says-whether-its-confirmed-songs`, version 1

The setting seasonal_kept_out names the kept-out seasons, separated by '|'; the default is halloween and christmas, and an empty value keeps none out. Curate > Seasonal shows a checkbox 'Keep out of everyday mixes' on every season, saved at once through PUT /api/web/seasonal/seasons/{season}; changing one season leaves the others as they are. An unknown season is refused; a stored value that cannot be read falls back to the default. The switch changes no mark: a season's songs stay in that season's own mix either way.

Serves:

- [A holiday's songs appear in that holiday's mix, and the user says for each holiday whether they also stay out of everyday mixes](requirements.md#20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m)

Proven by:

- `tests/unit/facades/test_seasonal_facade.py`
- `tests/unit/helpers/test_season_windows_helper.py`
- `ui/src/areas/curate/Seasonal.test.tsx`

<a id="20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr"></a>

## Evidence for a season is read in a fixed order of trust and only ever produces suggestions: a genre the title or album backs, the list of well-known songs, title and album words, and last a genre alone

Specification `20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr`, version 3

A scan reads a song's genre, title, album and artist tags. Each season has a narrow phrase list, matched as whole words in the title, then in the album; the earliest match wins. If a genre also names that season, the source is tag and scores 1.0. Else the list of well-known holiday songs is asked (source list): title and artist, or album and artist, score 0.95; a title that names one song scores 0.9 for any recording, so covers count. A listed title that other songs share, by another artist, counts (0.85) only with a genre tag of the season. Titles are compared without case, accents, punctuation and guests, as written and without bracketed words or words after a spaced dash. Else the phrase alone is the evidence (source text): 0.8 for the title, 0.6 for the album. A season genre that nothing backs is its own source, genre, the weakest evidence: it scores 0, is listed last, and its reason says that only the genre was found and among how many genres. Ambiguous words (Santa Monica, Zombie, Snowman, Wonderland) are not matched. Sound is not evidence. Scores are stored with a reason text. A scan replaces earlier suggestions, never overwrites a confirmed or rejected mark, and never changes a song's tags in the file. Words are in helpers/constants/seasons.py; the list is components/seasonal/holiday_songs.json, built by scripts/tools/build_holiday_songs.py.

Serves:

- [A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first](requirements.md#20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges)

Proven by:

- `tests/unit/components/seasonal/test_season_evidence_comp.py`

<a id="20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically"></a>

## Genre tags are grouped into configured families deterministically

Specification `20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically`, version 4

When family curation is enabled, a genre tag is assigned to the first configured family, in configured order, that has a keyword starting one of the tag's whole words, so specific families can precede broad ones. A tag matching no keyword joins the family most often carried by the other tags on its songs, weighted by play counts; ties resolve by family name; a tag with no such evidence stays its own family. An empty family configuration keeps one mix per tag. The default family list puts Death Metal, Heavy Metal, Melodic Death Metal, Metal, Power Metal and Symphonic Metal in the single family "Metal".

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/navidrome/test_genre_family_comp.py`
- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/facades/test_genre_sound.py`

<a id="20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent"></a>

## History-based mood mixes pick their seed from the user's weighted recent plays

Specification `20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent`, version 2

When a mood mix is requested with play history, the seed is chosen among indexed songs carrying the mood that the user has played. A play window of one week is widened a week at a time to four weeks until it holds at least three plays; plays are weighted by exponential decay with the configured half-life. If four weeks hold fewer than three plays, the whole year is used with each song weighted by its play count. The seed is the weighted cosine medoid of those songs' mood vectors, ties going to the higher weight. If no qualifying song was played during the year, no mix is produced and the request is answered as not found. The Navidrome mood-mix endpoint accepts portable track descriptors and the play history.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/components/navidrome/test_mood_seed_comp.py`
- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil"></a>

## Imported playlists match library songs on canonical song data in any file format

Intent `20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil`, version 1

Source tracks match library songs on the ISRC and title and artist read into one form, so MP3, MP4 and Vorbis files match alike.

Served by:

- [Streaming playlist imports produce reviewable, library-scoped M3U playlists](playlists.md#20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis)
- [A song's ISRC is read from every container into one canonical isrc tag](curate.md#20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag)
- [A playlist track's recording ID matches the library song with the same recording ID as an exact match first](playlists.md#20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r)
- [Playlist matching cuts featuring credits, and 'with' is a credit only in brackets](playlists.md#20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br)

Proven by:

- `tests/unit/components/playlist_import/test_metadata_normalizer_comp.py`

<a id="20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths"></a>

## Make a mix starts from a song, a mood, song to song, or a blend, on one form in three depths

Specification `20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths`, version 3

Playlists has one Make a mix form in place of separate Song path, Song alchemy and Mood mix screens. A start from one song, or a blend of songs to add and subtract, uses the song alchemy; song to song uses the song path between two different songs; a mood, alone or with a song, uses the mood mix. Each start makes its mix with the one API call that does it. The form says what is missing until it can make a mix, and while the mood mix index is not ready a mix from a song and a mood waits, says why and links to Settings. The mood mix holds up to 100 songs and takes the seasonal choice but no sound model, and the form says so. The form lives in the address, so a link can fill in the start, songs, mood and options, and a link that says auto makes its mix once on arrival. The quick path picks songs with the existing song search (a picker that takes one song closes its list once it has it) and makes the mix with one button; a short plain explanation sits behind Explain; sound model, weights and seasonal choice sit behind Advanced, and a song counts with weight 1 unless one was typed. A result can be played and downloaded as an M3U.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space, interactively](requirements.md#20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `ui/src/areas/playlists/MakeMix.test.tsx`
- `ui/src/areas/playlists/mixForm.test.ts`
- `ui/src/copy/songMix.test.tsx`

<a id="20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr"></a>

## Mood mixes rank mood carriers by the similarity of their mood-head contribution medoids

Specification `20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr`, version 3

A mood mix returns songs that carry the requested mood, ranked by cosine similarity between the seed song's and each candidate's unit medoid of audible musicnn mood-head contribution vectors. A contribution vector is computed from a patch's hidden-layer activation and the difference between the mood and not-mood output weights; embeddings or contribution vectors are never averaged. The seed itself is excluded, and library copies of the same normalized title-and-artist song appear once. Results are re-ranked to spread artists with the shared artist-repeat rule, without dropping candidates. A song carries a mood when its tags in the inclusive regular-or-stronger mood tier hold the registered output label for that mood; if that label is unavailable the mix is unavailable rather than treating every song as a carrier.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)
- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`
- `tests/unit/components/tagging/test_mood_gate_comp.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues"></a>

## Navidrome plugin enrolment uses a short-lived single-use code and issues a revocable per-client credential

Specification `20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues`, version 3

The enrol endpoint accepts only a one-time, short-lived enrolment code (stored hashed; its lifetime is ENROLMENT_CODE_TTL_SECONDS, a constant in nomarr/helpers/constants) and issues a revocable per-client credential. Later integration calls need that credential or the API key.

Serves:

- [Integration endpoints require the API key bearer, while the health check stays public](requirements.md#20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-)

Proven by:

- `tests/unit/interfaces/api/test_auth_helpers.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/infrastructure/test_navidrome_enrolment.py`

<a id="20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys"></a>

## Navidrome smart-playlist tag names are derived from Nomarr tag keys

Specification `20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys`, version 4

For Navidrome smart playlists a model tag key nom:{label}_{backbone}_{model_stem} is shown as nom-{label} (non-numeric) or nom-{label}-raw (numeric), labels with underscores converted to hyphens; mood-strict, mood-regular, mood-loose and effnet_ keys pass through with the nom- prefix; other keys have underscores converted to hyphens; the Navidrome field name replaces hyphens with underscores (TOML-safe).

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)
- [User smart-playlist queries are parsed as bounded, literal input](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_generate_smart_playlist_wf.py`

<a id="20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa"></a>

## Nomarr's Navidrome API exchanges portable track descriptors with an opaque song locator token

Specification `20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa`, version 3

Nomarr's Navidrome-facing API identifies tracks by portable descriptors (the descriptive fields a plugin can match on, such as title, artist, album, duration and track position), never by database ids. Every descriptor Nomarr returns also carries an opaque song locator token. Similarity, mood-mix and personal-playlist requests describe their seeds and plays by descriptor, and the plugin resolves descriptors to Navidrome's own ids.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/test_public_facade_semantic_concurrency.py`
- `tests/characterization/test_song_semantic_boundary.py`
- `tests/unit/components/navidrome/test_descriptor_match_comp.py`
- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_navidrome_if.py`
- `tests/unit/services/domain/test_navidrome_svc.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-"></a>

## Personal playlists search every taste cluster and select songs by playlist role

Specification `20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-`, version 4

Personal playlist builders run a nearest-neighbour search for each taste cluster against the backbone's cold vector store and merge the results without duplicates, ranking the merged pool. Every type returns nothing when the backbone's cold vector collection is empty; a type with a search but no qualifying songs still returns its entry with an empty song list. Familiar ("Your Favorites") keeps only songs the user has played and is empty when there is no play history. Discovery ("Discover Weekly") keeps only unplayed songs. Hidden Gems drops songs by any artist the user has played (with no known artist it behaves like Discovery) and never repeats a song Discovery picked for the same context, copies included. Universal ("Your Mix") re-ranks the whole pool, takes every stride-th song and shuffles the result. Genre playlists are one per genre family, built from recency-weighted family centroids, limited to the top families (a default and a maximum, constants in nomarr/helpers/constants; a larger request is clamped to the maximum) and skipping a family whose search returns fewer than the minimum song count (also a constant); no played tracks or no clusters gives no genre playlists.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/services/domain/test_navidrome_svc.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261223-054046-playlist-import-tries-a-track-s-musicbrainz-recording-id-before-any-othe"></a>

## Playlist import tries a track's MusicBrainz recording ID before any other match

Intent `20261223-054046-playlist-import-tries-a-track-s-musicbrainz-recording-id-before-any-othe`, version 1

When an imported track carries a MusicBrainz recording ID and a library song carries the same one, the track matches that song as an exact match before the ISRC, title-and-artist and fuzzy rules are tried.

Served by:

- [A playlist track's recording ID matches the library song with the same recording ID as an exact match first](playlists.md#20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r)

<a id="20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br"></a>

## Playlist matching cuts featuring credits, and 'with' is a credit only in brackets

Specification `20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br`, version 1

For matching, a title or artist is cut at the whole words feat., ft. or featuring, in brackets or after a space, and at '(with X)' in brackets. Unbracketed 'with', 'x' and '&' belong to the name (Dance with Me, Hall & Oates). An exact title and artist match is tried before a fuzzy one.

Serves:

- [Imported playlists match library songs on canonical song data in any file format](playlists.md#20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil)

Proven by:

- `tests/unit/components/playlist_import/test_metadata_normalizer_comp.py`

<a id="20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song"></a>

## Removing a duplicate passes its season decision to the kept song

Intent `20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song`, version 1

The kept song takes over the season decision of a removed copy unless it has one of its own.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)
- [A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first](requirements.md#20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges)

Served by:

- [A person's season decision beats other sources when removed copies disagree](playlists.md#20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/characterization/test_duplicates_pg.py`

<a id="20261223-084722-resolving-many-locator-tokens-to-descriptors-issues-the-same-number-of-s"></a>

## Resolving many locator tokens to descriptors issues the same number of SQL statements however many tokens there are

Specification `20261223-084722-resolving-many-locator-tokens-to-descriptors-issues-the-same-number-of-s`, version 1

Resolving locator tokens to portable descriptors resolves each distinct library once and reads all songs, metadata and tags for all locators together, so the number of SQL statements does not grow with the number of tokens. Inputs larger than one resolve batch are read in batches of that size.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/test_navidrome_descriptor_batch_pg.py`

<a id="20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-"></a>

## Resolving song tokens to track descriptors reports the tokens it could not resolve

Specification `20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-`, version 3

Resolving song tokens back to track descriptors returns a descriptor for each token that decodes and names a known library, and reports the rest as counts: missing_songs for well-formed tokens naming no song or library, refused_songs for malformed tokens. Nothing is dropped silently. An error while building a descriptor fails the request.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [Every operation that changes data reports what it changed](requirements.md#20261221-173300-every-operation-that-changes-data-reports-what-it-changed)

Proven by:

- `tests/characterization/test_navidrome_descriptor_batch_pg.py`
- `tests/unit/services/domain/test_navidrome_svc.py`

<a id="20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b"></a>

## Season dates are one setting of season, start and end per season; a date may move with Easter, an end before the start runs over New Year, and an unreadable value falls back to the defaults

Specification `20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b`, version 2

The seasons are new_year, valentines, mardi_gras, st_patricks, fourth_of_july, oktoberfest, halloween and christmas. The setting seasonal_windows holds 'season: MM-DD to MM-DD' entries separated by '|' and is empty by default. Defaults follow the 2026 schedule of Music Choice's seasonal channel (New Year's 12-30 to 01-01, Valentine's 02-02 to 02-15, Mardi Gras the two days before Ash Wednesday, St. Patrick's 03-01 to 03-21, Fourth of July 06-27 to 07-05, Oktoberfest 09-25 to 09-30, Halloween 10-01 to 10-31) with Christmas 11-01 to 01-02 from measured listening; they are constants in helpers/constants/seasons.py. A date may be written as days from Easter (easter-47), at most 180. A window whose end is before its start wraps over New Year; a season missing from the setting takes its default. Saving a value that cannot be read (bad date, unknown or repeated season, wrong shape) is refused with the reason; a stored value that cannot be read at run time falls back to the defaults. GET /v1/navidrome/seasons and the Curate Seasonal tab report each season's dates for its current or next run, whether today is in season, days until it starts, its confirmed song count and whether it is kept out.

Serves:

- [The dates of each season are settings the user can change](requirements.md#20261223-055500-the-dates-of-each-season-are-settings-the-user-can-change)

Proven by:

- `tests/unit/facades/test_seasonal_facade.py`
- `tests/unit/helpers/test_season_windows_helper.py`

<a id="20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-"></a>

## Seasonal suggestions are reviewed in Curate: accept, reject, mark yourself or mark all, and nothing affects a mix until a mark is confirmed

Specification `20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-`, version 2

A song holds at most one season mark with status suggested, confirmed or rejected and a source (user, tag, list, text, genre). Curate > Seasonal lists marks by status, season and source with paging. Accepting turns a suggestion into a confirmed mark, rejecting keeps it out of later suggestions, unmarking clears it, and the user can mark any song for a season directly (source user) or confirm all suggestions of one season and source at once. Row actions follow Curate's undo pattern: the row leaves at once and the request is sent after the undo window unless undone. Only confirmed marks are read by generators.

Serves:

- [A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first](requirements.md#20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/unit/facades/test_seasonal_facade.py`

<a id="20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na"></a>

## Smart playlist queries are bounded, typed, namespaced filters with safe Navidrome serialization

Specification `20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na`, version 4

Nomarr's Smart Playlist query interface must accept bounded expressions of the form `tag:KEY OPERATOR VALUE`, with typed numeric or string values and only the supported comparison/string operators. Unqualified keys receive the configured namespace exactly once, while standard Navidrome fields remain unprefixed. Boolean logic must preserve the user's grouping: flat AND/OR expressions and explicitly parenthesized nested groups are represented and executed as recursive intersections/unions, with nesting limited to the supported maximum; malformed, unbalanced, mixed-at-one-level, empty, overlong, or otherwise unsafe expressions are rejected rather than interpreted ambiguously. Generated playlists must serialize the same nested logic into Navidrome `.nsp` `all`/`any` structures, use only whitelisted sort fields, enforce the maximum track limit, and expose invalid queries as client errors rather than executing arbitrary SQL or sort expressions. Preview and generation must use the same parsed filter semantics.

Serves:

- [User smart-playlist queries are parsed as bounded, literal input](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_filter_engine_wf.py`
- `tests/unit/workflows/navidrome/test_generate_smart_playlist_wf.py`
- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`
- `tests/unit/workflows/navidrome/test_preview_smart_playlist_wf.py`

<a id="20261222-034800-smart-playlist-parser-limits-and-quoting-rules"></a>

## Smart-playlist parser limits and quoting rules

Specification `20261222-034800-smart-playlist-parser-limits-and-quoting-rules`, version 1

The parser enforces a maximum query length and group depth, rejects unbalanced parentheses and mixed operators at one level, recognises boolean operators outside quotes only, and unescapes quoted values.

Serves:

- [User smart-playlist queries are parsed as bounded, literal input](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`

<a id="20261221-073412-smart-playlist-preview-counts-every-match-and-returns-playable-sample-tr"></a>

## Smart-playlist preview shows how many songs match and a few to play

Specification `20261221-073412-smart-playlist-preview-counts-every-match-and-returns-playable-sample-tr`, version 4

Preview reads the query by the same rules as generation and reports how many songs match. It shows up to the preview limit of them, each with title, artist, album and its song token so the page can play it; a missing title, artist or album shows as empty, never null. A matching song that no longer resolves still counts but is not shown.

Serves:

- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [User smart-playlist queries are parsed as bounded, literal input](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_preview_smart_playlist_wf.py`

<a id="20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub"></a>

## Song alchemy steers a target vector toward added songs and away from subtracted songs

Specification `20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub`, version 1

Song alchemy's target is the unit-normalised sum of the added songs' unit vectors times their weights minus the subtracted songs' unit vectors times their weights. The result is the nearest songs to that target in the vector index, best first, leaving out every input song and its library copies, listing each recording once, with the shared artist re-ranking applied. A song added with a higher weight pulls the result toward it more than one with a lower weight, and a subtracted song moves the result away from itself.

Serves:

- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_alchemy_comp.py`

<a id="20261222-014954-spotify-playlists-are-read-only-through-the-spotify-web-api"></a>

## Spotify playlists are read only through the Spotify Web API

Specification `20261222-014954-spotify-playlists-are-read-only-through-the-spotify-web-api`, version 1

A Spotify playlist is read through the Spotify Web API client with the admin's client credentials. Only the playlist id, letters and digits taken from an open.spotify.com link or a spotify:playlist URI, comes from the user.

Serves:

- [Nomarr only contacts fixed known hosts or the hosts the admin configured](requirements.md#20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured)

<a id="20261221-061019-static-vector-result-playlists-are-bounded-ordered-m3u-exports-with-expl"></a>

## Static playlists are bounded, ordered M3U exports of song tokens with explicit missing-song reporting

Specification `20261221-061019-static-vector-result-playlists-are-bounded-ordered-m3u-exports-with-expl`, version 3

A static playlist request takes song tokens up to a fixed maximum (a constant in nomarr/helpers/constants), resolves them against the current library, keeps the caller's order for found songs, and reports tokens that resolve to no song as missing instead of claiming they were exported. The result is a valid M3U document with playlist and track metadata; missing songs are omitted from the file and reflected in the response count and list. An empty request returns an empty result without a database lookup.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

<a id="20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis"></a>

## Streaming playlist imports produce reviewable, library-scoped M3U playlists

Specification `20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis`, version 4

An authenticated playlist-import operation must accept a supported Spotify playlist URL or URI, a Deezer playlist URL, or a supported Deezer short link, fetch the source playlist metadata and all available tracks, and match those tracks against the selected library (or the whole imported library when no scope is supplied). Deezer import works without credentials; Spotify import requires configured client credentials and must report unavailable, private, missing, or otherwise inaccessible playlists as an error without pretending conversion succeeded.

Matching must prefer an exact ISRC match, then normalized exact title-and-artist metadata, then a scored fuzzy title/artist match. The result must preserve source order and expose per-track status, confidence, matched file, and alternatives (for ambiguous fuzzy matches), with counts for exact, fuzzy, ambiguous, and missing tracks. Ambiguous and missing tracks must remain visible for review and must not be silently included in the generated playlist. Successful exact or non-ambiguous fuzzy matches may be emitted as extended M3U entries with source metadata and library paths; an empty or unavailable library, invalid URL, failed fetch, or conversion error must be reported rather than yielding a misleading playlist.

The web client must let the user choose a library scope, see the summary counts, the unmatched tracks and every per-track match with its status, matched file and confidence, and download the resulting M3U. Credentials and source-fetch failures are represented by status/error messages, not exposed as secret values.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Imported playlists match library songs on canonical song data in any file format](playlists.md#20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil)

Proven by:

- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/components/playlist_import/test_deezer_fetcher_comp.py`
- `tests/unit/components/playlist_import/test_spotify_fetcher_comp.py`
- `tests/unit/components/playlist_import/test_track_matcher_comp.py`
- `tests/unit/components/playlist_import/test_url_parser_ssrf.py`
- `tests/unit/interfaces/web/test_playlist_import_if.py`
- `tests/unit/workflows/playlist_import/test_convert_playlist_wf.py`

<a id="20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token"></a>

## Subsonic requests carry the standard parameters and a salted MD5 token

Specification `20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token`, version 2

Requests go to {base_url}/rest/<endpoint>.view with u, t, s, v (1.16.1), c (nomarr) and f (json); t is md5(password + salt) with a fresh salt on every request. Repeated songId parameters carry a playlist's songs; playlistId replaces an existing playlist.

Serves:

- [Nomarr only contacts fixed known hosts or the hosts the admin configured](requirements.md#20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured)

Proven by:

- `tests/unit/components/navidrome/test_subsonic_client_comp.py`

<a id="20261221-073412-the-default-personal-playlist-backbone-names-a-backbone-nomarr-stores"></a>

## The default personal-playlist backbone names a backbone Nomarr stores

Specification `20261221-073412-the-default-personal-playlist-backbone-names-a-backbone-nomarr-stores`, version 2

The default personal-playlist backbone (pp_backbone_id) names an embedding backbone Nomarr stores ("effnet" or "musicnn"): a default matching no stored backbone makes personal playlists return no_data for every user.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/helpers/test_config_schema_defaults.py`

<a id="20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-"></a>

## The Navidrome API takes seasonal_songs (exclude by default, or include) on similar-track, mood-mix and playlist/generate, and a season for seasonal playlists

Specification `20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-`, version 2

POST similar-track, mood-mix and playlist/generate accept seasonal_songs 'exclude' (default: leaves out songs of the kept-out seasons) or 'include'. playlist/generate accepts playlist_type 'seasonal' with a required season (any season Nomarr knows); a season on any other type, or a seasonal type without a season, is a 422. GET /v1/navidrome/seasons lists each season with start, end, in_season, days_until_start, songs and kept_out.

Serves:

- [A holiday's songs appear in that holiday's mix, and the user says for each holiday whether they also stay out of everyday mixes](requirements.md#20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m)
- [The dates of each season are settings the user can change](requirements.md#20261223-055500-the-dates-of-each-season-are-settings-the-user-can-change)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_seasonal.py`

<a id="20261221-073412-the-navidrome-mood-mix-endpoint-requires-exactly-one-of-seed-or-history-"></a>

## The Navidrome mood-mix endpoint requires exactly one of seed or history and a count of 1 to 100

Specification `20261221-073412-the-navidrome-mood-mix-endpoint-requires-exactly-one-of-seed-or-history-`, version 2

POST /api/v1/navidrome/mood-mix is refused with 422 unless exactly one of a seed descriptor or a play history is given, and when count is outside 1..100.

Serves:

- [Integration endpoints require the API key bearer, while the health check stays public](requirements.md#20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`

<a id="20261221-011205-the-navidrome-page-creates-plugin-enrolment-codes-and-signs-out-plugins"></a>

## The Navidrome page creates plugin enrolment codes and signs out plugins

Specification `20261221-011205-the-navidrome-page-creates-plugin-enrolment-codes-and-signs-out-plugins`, version 2

The Navidrome tab of the Playlists page creates a one-time enrolment code for the Nomarr Navidrome plugin, shows it with a copy button and the time it expires, and says it has expired as soon as it does, without waiting for a re-render. It lists the signed-in plugin clients (name, signed in since) and signs one out after a confirmation; a failed sign-out shows its error. No step needs a hand-written API request.

Serves:

- [Integration endpoints require the API key bearer, while the health check stays public](requirements.md#20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-)

Proven by:

- `ui/src/lib/expiry.test.ts`

<a id="20261221-073412-the-navidrome-playlist-endpoint-requires-positive-sizes-and-a-named-trac"></a>

## The Navidrome playlist endpoint requires positive sizes and a named track per play

Specification `20261221-073412-the-navidrome-playlist-endpoint-requires-positive-sizes-and-a-named-trac`, version 2

POST /api/v1/navidrome/playlist/generate requires positive min_songs and max_songs (else 422) and every play names its track by locator token or descriptor (else 422).

Serves:

- [Integration endpoints require the API key bearer, while the health check stays public](requirements.md#20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-)

Proven by:

- `tests/unit/interfaces/test_route_authentication.py`

<a id="20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port"></a>

## The Navidrome plugin routes for song path and song alchemy exchange portable descriptors

Specification `20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port`, version 1

POST /api/v1/navidrome/song-path and POST /api/v1/navidrome/song-alchemy require the integration API key, take portable track descriptors for their songs, and answer portable descriptors with an opaque song locator token, so the plugin can push the result to Navidrome as a playlist. A descriptor that resolves to no analysed song answers 404.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/facades/test_song_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_song_mix.py`

<a id="20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir"></a>

## The seasonal mix is built from the user's own taste restricted to confirmed songs of one season, named Your <Season> Mix

Specification `20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir`, version 1

playlist/generate with playlist_type 'seasonal' and a season builds the playlist type seasonal_<season> named 'Your <Label> Mix': the user's plays of that season's confirmed songs seed an ANN search with the 'only' filter for that season, filled by exact ranking to the requested size. A season with no confirmed songs or an unknown season returns an empty playlist. Plays of seasonal songs are kept in the taste profile for this type only.

Serves:

- [A holiday's songs appear in that holiday's mix, and the user says for each holiday whether they also stay out of everyday mixes](requirements.md#20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/unit/workflows/navidrome/test_seasonal_generation.py`

<a id="20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r"></a>

## The song path and song alchemy web routes take song locator tokens and require a session

Specification `20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r`, version 1

POST /api/web/song-mix/path and POST /api/web/song-mix/alchemy require a session, take opaque song locator tokens, and answer the ordered songs (locator token, title, artist, album, and a score: for a path the cosine similarity to the previous song, for alchemy the similarity to the target). A refused request answers 400, an unknown song 404 and a missing vector index 503. GET /api/web/song-mix/backbones lists the backbones that have a searchable index and the default.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/facades/test_song_mix.py`
- `tests/unit/interfaces/web/test_song_mix_if.py`

<a id="20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier"></a>

## The Subsonic client answers ping with a boolean and raises SubsonicApiError for other API errors

Specification `20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier`, version 2

ping() answers True only for an ok response and False for a Subsonic error or a transport failure; other calls raise SubsonicApiError with the server's code and message and let HTTP errors propagate.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Proven by:

- `tests/unit/components/navidrome/test_subsonic_client_comp.py`

<a id="20261221-073412-the-taste-profile-is-absent-when-no-cluster-forms"></a>

## The taste profile is absent when no cluster forms

Specification `20261221-073412-the-taste-profile-is-absent-when-no-cluster-forms`, version 2

The taste profile is none when the play history is empty, when no play carries a usable song token, when no resolved song has a stored vector, or when no genre (and not the untagged group) reaches three vectored tracks; plays whose token is malformed or whose library no longer resolves are dropped silently and do not count toward the three-track minimum.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/components/navidrome/test_taste_profile_comp.py`

<a id="20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input"></a>

## User smart-playlist queries are parsed as bounded, literal input

Intent `20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input`, version 1

A query is limited in length and nesting, its quoted values are read as literal text, and malformed structure is refused.

Served by:

- [Smart playlist queries are bounded, typed, namespaced filters with safe Navidrome serialization](playlists.md#20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na)
- [Navidrome smart-playlist tag names are derived from Nomarr tag keys](playlists.md#20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys)
- [Smart-playlist preview shows how many songs match and a few to play](playlists.md#20261221-073412-smart-playlist-preview-counts-every-match-and-returns-playable-sample-tr)
- [Smart-playlist parser limits and quoting rules](playlists.md#20261222-034800-smart-playlist-parser-limits-and-quoting-rules)
- ["Is not" leaves out every song that carries the value](playlists.md#20261224-111040-is-not-leaves-out-every-song-that-carries-the-value)

<a id="20261221-073412-with-no-taste-profile-no-personal-playlists-are-generated-and-playlists-"></a>

## With no taste profile no personal playlists are generated, and playlists under min_songs are dropped

Specification `20261221-073412-with-no-taste-profile-no-personal-playlists-are-generated-and-playlists-`, version 2

When there is no taste profile no playlists are generated (empty list, warning logged, status no_data at the API), and each generated playlist with fewer than min_songs tracks is dropped; if all are dropped the result is empty and a warning is logged.

Serves:

- [Navidrome data remains owned by the plugin and crosses Nomarr only as request data](requirements.md#20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/services/domain/test_navidrome_svc.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`
