# Playlists and Navidrome

[All specifications](README.md)

<a id="20261224-111040-is-not-leaves-out-every-song-that-carries-the-value"></a>

## "Is not" leaves out every song that carries the value

Intent `20261224-111040-is-not-leaves-out-every-song-that-carries-the-value`, version 1

A negated condition in a smart playlist leaves out every song that carries a matching value, even when it carries other values too.

Serves:

- [Text a person types is taken literally and within bounds](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_filter_engine_wf.py`

<a id="20261225-230726-a-comparison-with-a-number-reads-the-stored-text-as-a-number"></a>

## A comparison with a number reads the stored text as a number

Specification `20261225-230726-a-comparison-with-a-number-reads-the-stored-text-as-a-number`, version 1

A comparison compares as text only when one side is not a number.

Serves:

- [Text a person types is taken literally and within bounds](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/integration/test_tag_match_statements_pg.py`
- `tests/unit/components/tagging/test_tag_query_comp.py`

<a id="20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts"></a>

## A Deezer short link is followed by hand, and only through Deezer hosts

Specification `20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts`, version 5

Resolving a Deezer short link follows each redirect by hand over HTTPS, and every hop must be deezer.com or a subdomain of it, with no credentials or port. An ordinary redirect-following request would go wherever the link says. A hop outside Deezer, more redirects than DEEZER_MAX_REDIRECTS, or an end URL without a numeric playlist id is refused.

Serves:

- [Nomarr only contacts fixed known hosts or the hosts the admin configured](requirements.md#20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured)

Proven by:

- `tests/unit/components/playlist_import/test_deezer_fetcher_hosts.py`

<a id="20261225-230638-a-generated-playlist-or-mix-leaves-out-its-seed"></a>

## A generated playlist or mix leaves out its seed

Intent `20261225-230638-a-generated-playlist-or-mix-leaves-out-its-seed`, version 1

The seed and its copies are left out of the result.

Served by:

- [Mood mixes compare what made each song sound like the mood, not the whole sound](playlists.md#20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr)
- [A duel shows the songs the two methods disagree about most](research.md#20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_path_comp.py`
- `tests/unit/components/research/test_compare_comp.py`
- `tests/unit/components/research/test_duel_comp.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`

<a id="20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed"></a>

## A generated playlist or mix lists each song once

Intent `20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed`, version 2

Library copies of one song count as one and the best-ranked copy is listed.

Served by:

- [Mood mixes compare what made each song sound like the mood, not the whole sound](playlists.md#20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr)
- [A trial's two playlists follow the same rules and have no per-artist cap](research.md#20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden)
- [A duel shows the songs the two methods disagree about most](research.md#20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to)
- [A mood mix without a seed song draws at random from the songs whose mood is strongest](playlists.md#20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `tests/unit/workflows/navidrome/test_generate_static_playlist_wf.py`

<a id="20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list"></a>

## A generated playlist spreads each artist across the list

Intent `20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list`, version 1

An artist's later songs move down the list; every song stays, and songs without an artist keep their place.

Served by:

- [An artist's next song is pushed back by a step in rank instead of being capped](playlists.md#20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank)
- [A mood mix without a seed song draws at random from the songs whose mood is strongest](playlists.md#20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`

<a id="20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically"></a>

## A genre no keyword places joins the family its songs otherwise carry

Specification `20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically`, version 6

A tag matching no keyword joins the family most often carried by the other tags on its songs, weighted by play counts; a tag with no such evidence stays its own family.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/navidrome/test_genre_family_comp.py`

<a id="20261225-230731-a-genre-tag-is-placed-by-keyword-in-the-first-configured-family-that-fit"></a>

## A genre tag is placed by keyword in the first configured family that fits

Specification `20261225-230731-a-genre-tag-is-placed-by-keyword-in-the-first-configured-family-that-fit`, version 1

A genre tag goes to the first configured family, in configured order, that has a keyword starting one of the tag's whole words, so specific families can precede broad ones.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/navidrome/test_genre_family_comp.py`

<a id="20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir"></a>

## A holiday's mix is the user's taste within that holiday's songs

Specification `20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir`, version 3

The user's plays of the season's confirmed songs are the starting point of the search, and the list is filled by exact ranking within those songs. A season with no confirmed songs, or one Nomarr does not know, gives an empty playlist.

Serves:

- [A holiday's songs appear in that holiday's mix](playlists.md#20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac)

Proven by:

- `tests/unit/workflows/navidrome/test_seasonal_generation.py`

<a id="20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac"></a>

## A holiday's songs appear in that holiday's mix

Intent `20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac`, version 2

Nomarr knows the holidays radio plays music for and builds a mix for each while it is on. The user can change the dates.

Served by:

- [The default season dates follow radio's holiday channels](playlists.md#20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b)
- [A holiday's mix is the user's taste within that holiday's songs](playlists.md#20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir)
- [A season date may move with Easter and a window may run over New Year](playlists.md#20261225-230758-a-season-date-may-move-with-easter-and-a-window-may-run-over-new-year)
- [An unreadable season setting is refused when saved and falls back when stored](playlists.md#20261225-230758-an-unreadable-season-setting-is-refused-when-saved-and-falls-back-when-s)

Proven by:

- `tests/unit/facades/test_seasonal_facade.py`
- `tests/unit/helpers/test_season_windows_helper.py`
- `tests/unit/interfaces/v1/test_navidrome_seasonal.py`

<a id="20261225-230746-a-link-is-a-deezer-short-link-only-when-its-host-is-exactly-link-deezer-"></a>

## A link is a Deezer short link only when its host is exactly link.deezer.com

Specification `20261225-230746-a-link-is-a-deezer-short-link-only-when-its-host-is-exactly-link-deezer-`, version 1

A playlist link counts as a Deezer short link only when its host is exactly link.deezer.com; a URL that merely contains that text is refused.

Serves:

- [Nomarr only contacts fixed known hosts or the hosts the admin configured](requirements.md#20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured)

Proven by:

- `tests/unit/components/playlist_import/test_url_parser_ssrf.py`

<a id="20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent"></a>

## A mood mix from play history starts from the song at the centre of recent plays

Specification `20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent`, version 4

Only plays that carry the mood count. The window of one week is widened a week at a time to four weeks until it holds at least three plays, weighted by exponential decay; otherwise the whole year is used, weighted by play count. The seed is the song closest to all the others (the weighted cosine medoid of their mood vectors), so it is a song that exists, which an average is not. With no qualifying play in the year there is no mix.

Serves:

- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/components/navidrome/test_mood_seed_comp.py`
- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood"></a>

## A mood mix without a seed song draws at random from the songs whose mood is strongest

Specification `20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood`, version 3

Without a seed the mix is a random draw from the songs in the mood's strict tier first, then from the regular tier when the strict one does not fill the mix, so making the mix again gives other songs. It needs no index, and each song's score is empty because no closeness was measured.

Serves:

- [A generated playlist or mix lists each song once](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `ui/src/areas/playlists/MakeMix.test.tsx`

<a id="20261225-230613-a-mood-whose-head-has-no-registered-label-has-no-mix"></a>

## A mood whose head has no registered label has no mix

Intent `20261225-230613-a-mood-whose-head-has-no-registered-label-has-no-mix`, version 1

A mood whose head has no registered label has no mix.

Proven by:

- `tests/unit/components/tagging/test_mood_gate_comp.py`

<a id="20261227-061835-a-number-given-for-a-numeric-field-is-a-number-even-in-quotes"></a>

## A number given for a numeric field is a number even in quotes

Specification `20261227-061835-a-number-given-for-a-numeric-field-is-a-number-even-in-quotes`, version 1

A number given for a numeric field, such as the year or a mood score, is a number even in quotes, because the rule editor quotes some numbers, such as +2020.

Serves:

- [Text a person types is taken literally and within bounds](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`

<a id="20261225-230703-a-person-s-decision-about-a-season-is-never-undone-by-nomarr"></a>

## A person's decision about a season is never undone by Nomarr

Intent `20261225-230703-a-person-s-decision-about-a-season-is-never-undone-by-nomarr`, version 1

What a person decided stays: a rejected suggestion is not made again, a later scan does not erase a mark a person made, and the decision moves along when the file is replaced by another recording.

Served by:

- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/characterization/pg_schema/test_song_reimport_scanned_pg.py`

<a id="20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag"></a>

## A person's season decision beats other sources when removed copies disagree

Specification `20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag`, version 2

When removed copies disagree about a season, a mark the user set beats one from another source, and after that a confirmation beats a rejection.

Serves:

- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`

<a id="20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query"></a>

## A play history is resolved with one title query, because Navidrome ends a plugin call after 30 s

Specification `20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query`, version 3

Resolving the plays one at a time would outlast the limit on a large history. The songs come back in the order of the request, and plays that match none are counted.

Serves:

- [Work over a library or a result page runs a fixed number of queries and holds one batch in memory](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/characterization/test_navidrome_descriptor_batch_pg.py`
- `tests/unit/components/navidrome/test_descriptor_match_comp.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`

<a id="20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or"></a>

## A playlist file is saved only into a library root that exists and holds something

Intent `20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or`, version 5

An unmounted share looks like a missing or empty folder, and creating it would hide the mount. The output folder resolves inside that root.

Serves:

- [Every library file access stays inside a configured library root, checked on the canonical path](requirements.md#20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked)

Proven by:

- `tests/unit/components/navidrome/test_m3u_comp.py`

<a id="20261225-230653-a-playlist-file-save-is-whole-or-not-at-all"></a>

## A playlist file save is whole or not at all

Intent `20261225-230653-a-playlist-file-save-is-whole-or-not-at-all`, version 1

The file is replaced atomically. Each save writes its own working file, so two saves of the same playlist at once leave one complete playlist, and a save that fails changes nothing.

Serves:

- [Every library file access stays inside a configured library root, checked on the canonical path](requirements.md#20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked)

Proven by:

- `tests/unit/components/navidrome/test_m3u_comp.py`

<a id="20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues"></a>

## A plugin signs in once with a short-lived single-use code and gets a credential of its own

Specification `20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues`, version 6

The code is stored hashed and ends after its first use or its lifetime. The plugin then holds its own credential, not the API key, so signing out one plugin leaves the others and the API key alone.

Serves:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)
- [One code is all the Navidrome plugin needs to connect](playlists.md#20261224-131634-one-code-is-all-the-navidrome-plugin-needs-to-connect)
- [Each Navidrome plugin can be signed out on its own](playlists.md#20261225-230718-each-navidrome-plugin-can-be-signed-out-on-its-own)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/infrastructure/test_navidrome_enrolment.py`
- `ui/src/lib/expiry.test.ts`

<a id="20261225-230707-a-request-leaves-out-the-songs-of-kept-out-seasons"></a>

## A request leaves out the songs of kept-out seasons

Intent `20261225-230707-a-request-leaves-out-the-songs-of-kept-out-seasons`, version 1

A request leaves them out unless a starting song is itself confirmed for such a season or the request asks to include them. Suggested and rejected marks never exclude anything.

Serves:

- [The user says for each holiday whether its songs stay out of everyday mixes](playlists.md#20261225-230702-the-user-says-for-each-holiday-whether-its-songs-stay-out-of-everyday-mi)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/characterization/test_song_mix_requests_pg.py`
- `tests/unit/interfaces/v1/test_navidrome_seasonal.py`
- `tests/unit/services/domain/test_vector_search_svc.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/navidrome/test_seasonal_generation.py`
- `ui/src/areas/playlists/MakeMix.test.tsx`

<a id="20261227-061835-a-rule-on-text-compares-its-value-as-typed"></a>

## A rule on text compares its value as typed

Specification `20261227-061835-a-rule-on-text-compares-its-value-as-typed`, version 1

A smart-playlist rule on a text field, or one that looks for a part of a text, compares its value as typed, even when it looks like a number: "001" is not 1.

Serves:

- [Text a person types is taken literally and within bounds](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`

<a id="20261225-230758-a-season-date-may-move-with-easter-and-a-window-may-run-over-new-year"></a>

## A season date may move with Easter and a window may run over New Year

Specification `20261225-230758-a-season-date-may-move-with-easter-and-a-window-may-run-over-new-year`, version 1

A date may be written as days from Easter, because Mardi Gras moves with it, and a window whose end is before its start runs over New Year.

Serves:

- [A holiday's songs appear in that holiday's mix](playlists.md#20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac)

Proven by:

- `tests/unit/helpers/test_season_windows_helper.py`

<a id="20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr"></a>

## A season is suggested from words and a list of known songs, never from sound, and a genre alone counts least

Specification `20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr`, version 5

Files are often tagged with a season genre they do not deserve, and covers of a holiday song sound like anything. The order of trust is: a genre that the title or album backs, the list of well-known songs, season words in the title or album as whole words, and last a genre nothing backs, which scores 0. A well-known title that ordinary songs share counts only with its artist or a genre of the season. Ambiguous words (Santa Monica, Zombie, Snowman, Wonderland) are not matched. The list is components/seasonal/holiday_songs.json, built by scripts/tools/build_holiday_songs.py.

Serves:

- [A song is seasonal only on the user's word](playlists.md#20261224-131634-a-song-is-seasonal-only-on-the-user-s-word)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/unit/components/seasonal/test_season_evidence_comp.py`

<a id="20261224-131634-a-song-is-seasonal-only-on-the-user-s-word"></a>

## A song is seasonal only on the user's word

Intent `20261224-131634-a-song-is-seasonal-only-on-the-user-s-word`, version 2

Evidence Nomarr reads for itself produces suggestions, never marks, and a suggestion changes no mix until the user accepts it. Each suggestion shows its source and reason.

Served by:

- [A season is suggested from words and a list of known songs, never from sound, and a genre alone counts least](playlists.md#20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr)
- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`

<a id="20261221-061020-a-personal-taste-profile-is-a-bounded-set-of-recency-weighted-l2-normali"></a>

## A taste profile is a few weighted centres, one per genre, not one average

Specification `20261221-061020-a-personal-taste-profile-is-a-bounded-set-of-recency-weighted-l2-normali`, version 4

One average over several tastes would sit between them and sound like none. Each play is weighted by log(1+playcount) times an exponential decay on days since last play. Tracks are grouped by genre tag; a genre becomes a cluster only when at least three of its tracks have a stored vector, and tracks with no genre form one "untagged" cluster. Each cluster is the weighted average of its tracks' vectors, scaled to unit length. There is no profile when neither a genre nor the untagged group reaches three. Every play counts, also a single one; a play whose song cannot be found is skipped.

Serves:

- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/components/navidrome/test_taste_profile_comp.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song"></a>

## A track described by a plugin is found by title first, then narrowed in widening steps

Specification `20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song`, version 4

Candidates are library songs with the same title ignoring case. They are narrowed by title, artist, album and duration within a small tolerance; then title, album, album artist, track and disc; then title, artist and duration; then title and artist, and the first step with a match wins. Several library copies matching at the same step resolve to one copy (closest duration, then lowest path) instead of failing.

Serves:

- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/components/navidrome/test_descriptor_match_comp.py`

<a id="20261225-230703-accepting-all-suggestions-covers-those-not-yet-loaded"></a>

## Accepting all suggestions covers those not yet loaded

Intent `20261225-230703-accepting-all-suggestions-covers-those-not-yet-loaded`, version 1

Accepting all accepts every suggestion, not only the ones already loaded.

Proven by:

- `tests/unit/facades/test_seasonal_facade.py`

<a id="20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank"></a>

## An artist's next song is pushed back by a step in rank instead of being capped

Specification `20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank`, version 5

The second song moves to rank+step, the third to rank+2*step, ties going to the lower original rank, so one artist alone still fills the list. The default step is a share of the list length, minimum 1 while on, and can be changed in Settings; a share of 0 turns it off. Songs without an artist are never pushed back.

Serves:

- [A generated playlist spreads each artist across the list](playlists.md#20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_path_comp.py`
- `tests/unit/components/navidrome/test_artist_rerank_comp.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261225-230758-an-unreadable-season-setting-is-refused-when-saved-and-falls-back-when-s"></a>

## An unreadable season setting is refused when saved and falls back when stored

Specification `20261225-230758-an-unreadable-season-setting-is-refused-when-saved-and-falls-back-when-s`, version 1

Saving a value that cannot be read is refused with the reason; a stored value that cannot be read falls back to the defaults.

Serves:

- [A holiday's songs appear in that holiday's mix](playlists.md#20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac)

Proven by:

- `tests/unit/facades/test_seasonal_facade.py`
- `tests/unit/helpers/test_season_windows_helper.py`

<a id="20261225-230643-doubtful-matches-of-an-imported-playlist-are-shown-for-review"></a>

## Doubtful matches of an imported playlist are shown for review

Intent `20261225-230643-doubtful-matches-of-an-imported-playlist-are-shown-for-review`, version 1

Ambiguous and missing tracks stay visible for review and are never silently put into the playlist.

Proven by:

- `tests/unit/components/playlist_import/test_track_matcher_comp.py`
- `tests/unit/workflows/playlist_import/test_convert_playlist_wf.py`

<a id="20261225-230718-each-navidrome-plugin-can-be-signed-out-on-its-own"></a>

## Each Navidrome plugin can be signed out on its own

Intent `20261225-230718-each-navidrome-plugin-can-be-signed-out-on-its-own`, version 1

Each plugin can be signed out on its own.

Served by:

- [A plugin signs in once with a short-lived single-use code and gets a credential of its own](playlists.md#20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues)

<a id="20261224-131930-enrolment-hands-the-plugin-the-cloudflare-access-service-token-when-one-"></a>

## Enrolment hands the plugin the Cloudflare Access service token when one is set up

Specification `20261224-131930-enrolment-hands-the-plugin-the-cloudflare-access-service-token-when-one-`, version 1

A Nomarr behind Cloudflare Access refuses a plugin outside the home network before Nomarr sees the request. The answer to an enrolment therefore carries the client id and secret of the service token, and nothing when none is configured.

Serves:

- [One code is all the Navidrome plugin needs to connect](playlists.md#20261224-131634-one-code-is-all-the-navidrome-plugin-needs-to-connect)

Proven by:

- `tests/unit/services/infrastructure/test_navidrome_enrolment.py`

<a id="20261225-230731-familiar-discovery-and-hidden-gems-differ-by-which-songs-they-keep"></a>

## Familiar, Discovery and Hidden Gems differ by which songs they keep

Specification `20261225-230731-familiar-discovery-and-hidden-gems-differ-by-which-songs-they-keep`, version 1

Familiar keeps only songs the user has played, Discovery only unplayed ones. Hidden Gems drops songs by any artist the user has played and never repeats a song Discovery picked.

Serves:

- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`

<a id="20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br"></a>

## Featuring credits are cut before matching, and 'with' is a credit only in brackets

Specification `20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br`, version 3

A title or artist is cut at the whole words feat., ft. or featuring, in brackets or after a space, and at '(with X)' in brackets. Unbracketed 'with', 'x' and '&' belong to the name (Dance with Me, Hall & Oates).

Serves:

- [Imported playlists match library songs in any file format](playlists.md#20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil)

Proven by:

- `tests/unit/components/playlist_import/test_metadata_normalizer_comp.py`

<a id="20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil"></a>

## Imported playlists match library songs in any file format

Intent `20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil`, version 3

Source tracks match library songs on MusicBrainz recording ID, ISRC, then title and artist read into one form, so MP3, MP4 and Vorbis files match alike. The result keeps the source order.

Served by:

- [Playlist import tries the most certain match first](playlists.md#20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r)
- [Featuring credits are cut before matching, and 'with' is a credit only in brackets](playlists.md#20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br)

Proven by:

- `tests/unit/components/playlist_import/test_deezer_fetcher_comp.py`
- `tests/unit/components/playlist_import/test_metadata_normalizer_comp.py`
- `tests/unit/components/playlist_import/test_spotify_fetcher_comp.py`
- `tests/unit/workflows/playlist_import/test_convert_playlist_wf.py`

<a id="20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se"></a>

## Kept-out holiday songs are left out inside the search, not filtered from its result

Specification `20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se`, version 5

Filtering afterwards would return short lists. The vector search takes a season filter: 'exclude' leaves out songs confirmed for a kept-out season; 'only' returns the songs confirmed for a season, ranked exactly.

Serves:

- [The user says for each holiday whether its songs stay out of everyday mixes](playlists.md#20261225-230702-the-user-says-for-each-holiday-whether-its-songs-stay-out-of-everyday-mi)

Proven by:

- `tests/unit/workflows/navidrome/test_seasonal_generation.py`

<a id="20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths"></a>

## Make a mix is one form for every way to start

Specification `20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths`, version 5

A song, a mood, two songs or a blend are starts of the same form in place of separate screens, and each start makes its mix with the one API call that does it. The form says what is missing until it can make a mix. A link can fill it in, and a link that says auto makes its mix once on arrival.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)
- [What a page shows is in its address, so any area can link to it](requirements.md#20261224-111054-the-open-tab-is-in-the-address)

Proven by:

- `ui/src/areas/playlists/MakeMix.test.tsx`
- `ui/src/areas/playlists/mixForm.test.ts`

<a id="20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr"></a>

## Mood mixes compare what made each song sound like the mood, not the whole sound

Specification `20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr`, version 6

A patch's contribution to a mood is its hidden-layer activation times the difference between the mood and not-mood output weights. A song is represented by the medoid of its audible patches' contributions, a patch that exists; embeddings or contribution vectors are never averaged. Candidates are the songs that carry the mood in the regular tier or stronger, ranked by cosine similarity to the seed.

Serves:

- [A generated playlist or mix lists each song once](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)
- [A generated playlist or mix leaves out its seed](playlists.md#20261225-230638-a-generated-playlist-or-mix-leaves-out-its-seed)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`
- `tests/unit/components/tagging/test_mood_gate_comp.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b"></a>

## Navidrome's data stays with its plugin; Nomarr only uses what a request brings

Intent `20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b`, version 1

Nomarr never stores Navidrome track identifiers, mappings or play history. Requests describe tracks by what a plugin can match on, such as title, artist, album and duration, and may bring plays, which are used for that answer only. The plugin turns answers into Navidrome's own songs.

Served by:

- [A taste profile is a few weighted centres, one per genre, not one average](playlists.md#20261221-061020-a-personal-taste-profile-is-a-bounded-set-of-recency-weighted-l2-normali)
- [A mood mix from play history starts from the song at the centre of recent plays](playlists.md#20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent)
- [Personal playlists search every taste cluster](playlists.md#20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-)
- [A play history is resolved with one title query, because Navidrome ends a plugin call after 30 s](playlists.md#20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query)
- [A track described by a plugin is found by title first, then narrowed in widening steps](playlists.md#20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song)
- [Familiar, Discovery and Hidden Gems differ by which songs they keep](playlists.md#20261225-230731-familiar-discovery-and-hidden-gems-differ-by-which-songs-they-keep)
- [Playlists are made per genre family and kept only above a minimum size](playlists.md#20261225-230731-playlists-are-made-per-genre-family-and-kept-only-above-a-minimum-size)
- [Universal playlists take a strided, shuffled sample of the whole pool](playlists.md#20261225-230731-universal-playlists-take-a-strided-shuffled-sample-of-the-whole-pool)

Proven by:

- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_song_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_navidrome_if.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`

<a id="20261225-080710-nomarr-signs-in-to-navidrome-with-an-api-key-sent-in-the-body-of-the-req"></a>

## Nomarr signs in to Navidrome with an API key, sent in the body of the request

Specification `20261225-080710-nomarr-signs-in-to-navidrome-with-an-api-key-sent-in-the-body-of-the-req`, version 3

API keys came with Navidrome 0.65.0, so that is the oldest version Nomarr works with. The older Subsonic sign-in is an MD5 of the password that keeps working until the password changes, and is not supported. The key goes in the body of the request, never in the address: an address ends up in proxy logs and in the text of connection errors.

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)

Proven by:

- `tests/unit/components/navidrome/test_subsonic_client_comp.py`

<a id="20261224-131634-one-code-is-all-the-navidrome-plugin-needs-to-connect"></a>

## One code is all the Navidrome plugin needs to connect

Intent `20261224-131634-one-code-is-all-the-navidrome-plugin-needs-to-connect`, version 2

The user makes a code in Nomarr and enters it in the plugin; nothing else has to be copied, looked up or typed as an API request.

Served by:

- [A plugin signs in once with a short-lived single-use code and gets a credential of its own](playlists.md#20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues)
- [Enrolment hands the plugin the Cloudflare Access service token when one is set up](playlists.md#20261224-131930-enrolment-hands-the-plugin-the-cloudflare-access-service-token-when-one-)

<a id="20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-"></a>

## Personal playlists search every taste cluster

Specification `20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-`, version 6

One nearest-neighbour search runs per cluster and the results are merged without duplicates.

Serves:

- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r"></a>

## Playlist import tries the most certain match first

Specification `20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r`, version 3

A track is matched by its MusicBrainz recording ID, then ISRC, then exact title and artist, then a scored fuzzy match. A track without an ID, or whose ID no song carries, falls through to the next rule. When several songs share the exact title and artist once notes such as (Live) are left out, the song with the same note as the playlist's track is taken, whatever order the songs come in.

Serves:

- [Imported playlists match library songs in any file format](playlists.md#20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil)

Proven by:

- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/components/playlist_import/test_track_matcher_comp.py`

<a id="20261225-230731-playlists-are-made-per-genre-family-and-kept-only-above-a-minimum-size"></a>

## Playlists are made per genre family and kept only above a minimum size

Specification `20261225-230731-playlists-are-made-per-genre-family-and-kept-only-above-a-minimum-size`, version 1

Genre playlists are one per genre family. A playlist with fewer songs than asked for as a minimum is dropped.

Serves:

- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`
- `tests/unit/workflows/navidrome/test_generate_playlists_wf.py`

<a id="20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na"></a>

## Preview, generation and the exported smart playlist read one parsed query

Intent `20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na`, version 7

A query is parsed once into nested AND and OR groups, and the preview, the generated list and Navidrome's .nsp file are all made from that, so they cannot disagree.

Serves:

- [Text a person types is taken literally and within bounds](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_filter_engine_wf.py`
- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`

<a id="20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song"></a>

## Removing a duplicate passes its season decision to the kept song

Intent `20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song`, version 3

The kept song takes over the season decision of a removed copy unless it has one of its own. When passing it on fails, that is reported and no file is deleted.

Serves:

- [A song is seasonal only on the user's word](playlists.md#20261224-131634-a-song-is-seasonal-only-on-the-user-s-word)
- [Duplicate songs are found from evidence Nomarr can show](curate.md#20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)
- [A person's decision about a season is never undone by Nomarr](playlists.md#20261225-230703-a-person-s-decision-about-a-season-is-never-undone-by-nomarr)
- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Served by:

- [A person's season decision beats other sources when removed copies disagree](playlists.md#20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag)

Proven by:

- `tests/characterization/pg_schema/test_seasonal_pg.py`
- `tests/characterization/test_duplicates_pg.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys"></a>

## Smart-playlist fields use the names the files carry

Specification `20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys`, version 5

A field is named like the file's tag, nom:{label}, without backbone and model stem, with colons and hyphens turned into underscores (nom_happy), because TOML and Navidrome need it.

Serves:

- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)

Proven by:

- `tests/unit/workflows/navidrome/test_generate_smart_playlist_wf.py`

<a id="20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub"></a>

## Song alchemy searches around one steered vector

Specification `20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub`, version 2

The target is the unit-normalised sum of the added songs' unit vectors times their weights minus the subtracted songs' unit vectors times their weights. The result is the nearest songs to that target, best first, without the input songs and their copies. Songs that cancel each other out are refused; the tolerance covers the rounding of stored float16 vectors, not two songs that merely sound alike.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space](playlists.md#20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_alchemy_comp.py`
- `tests/unit/components/ml/vectors/test_song_mix_edge_cases.py`

<a id="20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s"></a>

## Song path and song alchemy build playlists by moving through the sound space

Intent `20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s`, version 2

A user can ask for a playlist that walks smoothly from a start song to an end song, or for a mix steered toward some songs and away from others. Every analysed song can be used, indexed yet or not.

Served by:

- [Song alchemy searches around one steered vector](playlists.md#20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub)
- [A song path is smoothed after picking, so its steps are about equally far apart](explore.md#20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-)

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/characterization/test_vibe_pipeline_pg.py`
- `tests/unit/components/ml/vectors/test_song_mix_hot_seeds.py`
- `tests/unit/interfaces/web/test_song_mix_if.py`

<a id="20261225-230718-song-path-and-song-alchemy-refuse-what-they-cannot-do"></a>

## Song path and song alchemy refuse what they cannot do

Intent `20261225-230718-song-path-and-song-alchemy-refuse-what-they-cannot-do`, version 1

A request they cannot honour is refused with the reason, and never answered with a shorter or different list.

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/characterization/test_song_mix_requests_pg.py`
- `tests/unit/components/ml/vectors/test_ml_song_alchemy_comp.py`
- `tests/unit/components/ml/vectors/test_song_mix_edge_cases.py`
- `tests/unit/components/ml/vectors/test_song_mix_hot_seeds.py`
- `tests/unit/facades/test_song_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_song_mix.py`
- `tests/unit/interfaces/web/test_song_mix_if.py`
- `ui/src/areas/playlists/MakeMix.test.tsx`

<a id="20261225-230718-song-path-and-song-alchemy-stay-fast-on-a-large-library"></a>

## Song path and song alchemy stay fast on a large library

Intent `20261225-230718-song-path-and-song-alchemy-stay-fast-on-a-large-library`, version 1

Song path and song alchemy both answer on a library of tens of thousands of songs in well under a second.

Proven by:

- `tests/characterization/test_song_mix_pg.py`
- `tests/characterization/test_song_mix_requests_pg.py`

<a id="20261225-230804-talk-is-left-out-inside-the-vector-search"></a>

## Talk is left out inside the vector search

Specification `20261225-230804-talk-is-left-out-inside-the-vector-search`, version 1

Talk is left out inside the vector search, because filtering afterwards would return short lists.

Serves:

- [Talk is left out of every playlist, mix and search result Nomarr makes](playlists.md#20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes)
- [Without the text search model nothing is taken for talk](explore.md#20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk)

Proven by:

- `tests/characterization/pg_schema/test_talk_pg.py`
- `tests/characterization/test_song_mix_requests_pg.py`

<a id="20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes"></a>

## Talk is left out of every playlist, mix and search result Nomarr makes

Intent `20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes`, version 2

Skits, voicemails, interviews and other recordings of people talking are not songs anyone wants in a playlist. Nomarr leaves them out of personal playlists, mixes, similar songs, song paths and text search, and plays of them do not count toward a listener's taste. A starting track the person chose that is itself talk lifts this, and so does a text search that asks for talk in words.

Served by:

- [A track counts as talk when its sound is closer to descriptions of talk than to descriptions of music](explore.md#20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-)
- [A search asks for talk by its words](explore.md#20261225-230804-a-search-asks-for-talk-by-its-words)
- [Talk is left out inside the vector search](playlists.md#20261225-230804-talk-is-left-out-inside-the-vector-search)

Proven by:

- `tests/unit/facades/test_mood_mix.py`
- `tests/unit/facades/test_navidrome_talk.py`
- `tests/unit/facades/test_song_mix.py`
- `tests/unit/facades/test_text_search.py`
- `tests/unit/services/domain/test_vector_search_svc.py`
- `tests/unit/services/test_text_search_talk.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/test_talk_left_out.py`

<a id="20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input"></a>

## Text a person types is taken literally and within bounds

Intent `20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input`, version 2

Percent, underscore and backslash are ordinary characters in searches, and quoted values in a smart playlist are read as literal text. A smart-playlist query is limited in length and nesting, and a malformed or ambiguous one is refused, not guessed at.

Served by:

- [Preview, generation and the exported smart playlist read one parsed query](playlists.md#20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na)
- ["Is not" leaves out every song that carries the value](playlists.md#20261224-111040-is-not-leaves-out-every-song-that-carries-the-value)
- [A comparison with a number reads the stored text as a number](playlists.md#20261225-230726-a-comparison-with-a-number-reads-the-stored-text-as-a-number)
- [Unqualified keys receive the configured namespace exactly once](playlists.md#20261225-230726-unqualified-keys-receive-the-configured-namespace-exactly-once)
- [A number given for a numeric field is a number even in quotes](playlists.md#20261227-061835-a-number-given-for-a-numeric-field-is-a-number-even-in-quotes)
- [A rule on text compares its value as typed](playlists.md#20261227-061835-a-rule-on-text-compares-its-value-as-typed)

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/characterization/pg_schema/test_song_search_pg.py`
- `tests/characterization/test_scan_persistence_pg.py`
- `tests/characterization/test_song_tag_literal_search_pg.py`
- `tests/unit/facades/test_text_search.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`
- `tests/unit/workflows/navidrome/test_preview_smart_playlist_wf.py`
- `ui/src/lib/playlists.test.ts`

<a id="20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b"></a>

## The default season dates follow radio's holiday channels

Specification `20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b`, version 5

The defaults follow the 2026 schedule of Music Choice's seasonal channel, with Christmas from measured listening.

Serves:

- [A holiday's songs appear in that holiday's mix](playlists.md#20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac)

Proven by:

- `tests/unit/helpers/test_season_windows_helper.py`

<a id="20261225-230721-the-navidrome-connection-test-checks-the-right-to-start-a-rescan"></a>

## The Navidrome connection test checks the right to start a rescan

Intent `20261225-230721-the-navidrome-connection-test-checks-the-right-to-start-a-rescan`, version 1

The connection test succeeds only when the key's account may start a rescan, which takes an admin, and it starts none: a key without that right would otherwise look connected while every rescan failed.

Proven by:

- `tests/unit/components/navidrome/test_subsonic_client_comp.py`

<a id="20261225-230702-the-user-says-for-each-holiday-whether-its-songs-stay-out-of-everyday-mi"></a>

## The user says for each holiday whether its songs stay out of everyday mixes

Intent `20261225-230702-the-user-says-for-each-holiday-whether-its-songs-stay-out-of-everyday-mi`, version 1

For each holiday the user chooses whether its confirmed songs stay out of everyday mixes and the taste profile, or play all year too, because many holidays' songs are ordinary good songs the rest of the year. Christmas and Halloween start kept out; the others start in the pool.

Served by:

- [Kept-out holiday songs are left out inside the search, not filtered from its result](playlists.md#20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se)
- [A request leaves out the songs of kept-out seasons](playlists.md#20261225-230707-a-request-leaves-out-the-songs-of-kept-out-seasons)

Proven by:

- `tests/unit/facades/test_seasonal_facade.py`
- `tests/unit/helpers/test_season_windows_helper.py`
- `tests/unit/workflows/navidrome/test_seasonal_generation.py`
- `ui/src/areas/curate/Seasonal.test.tsx`

<a id="20261225-230731-universal-playlists-take-a-strided-shuffled-sample-of-the-whole-pool"></a>

## Universal playlists take a strided, shuffled sample of the whole pool

Specification `20261225-230731-universal-playlists-take-a-strided-shuffled-sample-of-the-whole-pool`, version 1

Universal re-ranks the whole pool, takes every stride-th song and shuffles the result.

Serves:

- [Navidrome's data stays with its plugin; Nomarr only uses what a request brings](playlists.md#20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b)

Proven by:

- `tests/unit/components/navidrome/test_playlist_builder_comp.py`

<a id="20261225-230726-unqualified-keys-receive-the-configured-namespace-exactly-once"></a>

## Unqualified keys receive the configured namespace exactly once

Specification `20261225-230726-unqualified-keys-receive-the-configured-namespace-exactly-once`, version 1

Standard Navidrome fields remain unprefixed, while unqualified keys receive the namespace.

Serves:

- [Text a person types is taken literally and within bounds](playlists.md#20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input)

Proven by:

- `tests/unit/workflows/navidrome/test_generate_smart_playlist_wf.py`
- `tests/unit/workflows/navidrome/test_parse_smart_playlist_query_wf.py`
