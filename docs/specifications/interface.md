# The web pages

[All specifications](README.md)

<a id="20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map"></a>

## A box on the map gives an even spread of what lies in it

Specification `20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map`, version 4

Taking the first 200 songs of a large box would take them from one corner. A list from an area is spread evenly over everything the box holds, and a line gives songs in even steps from one end to the other.

Serves:

- [The page says when it shows, searches or saves only a part](interface.md#20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file)
- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `ui/src/areas/explore/MapResults.test.tsx`
- `ui/src/areas/explore/mapPick.test.ts`

<a id="20261225-230648-a-change-made-from-a-page-acts-only-on-what-is-on-the-screen"></a>

## A change made from a page acts only on what is on the screen

Intent `20261225-230648-a-change-made-from-a-page-acts-only-on-what-is-on-the-screen`, version 1

A change acts only on what is on the screen.

<a id="20261225-230654-a-control-used-in-two-areas-is-the-same-component-in-both"></a>

## A control used in two areas is the same component in both

Intent `20261225-230654-a-control-used-in-two-areas-is-the-same-component-in-both`, version 1

A control that helps in two places may appear in both, as the same component with the same words.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/lib/settingsSearch.test.ts`

<a id="20261227-061835-a-finished-save-clears-only-the-edits-it-saved"></a>

## A finished save clears only the edits it saved

Specification `20261227-061835-a-finished-save-clears-only-the-edits-it-saved`, version 1

What was typed in a form while its save ran is not saved yet, so it stays in the form as an unsaved edit.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [Stored configuration holds only known, valid keys](api.md#20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch)

Proven by:

- `ui/src/lib/drafts.test.tsx`

<a id="20261226-060352-a-list-that-got-shorter-than-the-page-shown-goes-back-to-its-last-page"></a>

## A list that got shorter than the page shown goes back to its last page

Specification `20261226-060352-a-list-that-got-shorter-than-the-page-shown-goes-back-to-its-last-page`, version 1

Removing the last songs of the last page would otherwise leave an empty page that says nothing is left.

Serves:

- [Song and tag listings return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `ui/src/lib/paging.test.tsx`

<a id="20261225-230548-a-person-can-sign-out-in-the-web-interface"></a>

## A person can sign out in the web interface

Intent `20261225-230548-a-person-can-sign-out-in-the-web-interface`, version 1

Signing out ends the session on the server and forgets it in this browser, also when Nomarr cannot be reached at that moment.

Proven by:

- `ui/src/app/Login.test.tsx`

<a id="20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs"></a>

## A shown result belongs to the inputs on the page, or says what it was made from

Intent `20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs`, version 3

A superseded response is dropped rather than replacing the displayed result, and real errors are shown. A list stays labelled with the search or form that made it, and says so when that has changed since.

Proven by:

- `ui/src/areas/curate/undo.test.tsx`
- `ui/src/areas/explore/TextSearch.test.tsx`
- `ui/src/areas/playlists/MakeMix.test.tsx`
- `ui/src/lib/songs.test.ts`

<a id="20261227-061835-an-empty-secret-field-keeps-the-saved-secret"></a>

## An empty secret field keeps the saved secret

Specification `20261227-061835-an-empty-secret-field-keeps-the-saved-secret`, version 1

A secret field in Settings shows no saved value, so an empty field means unchanged. It is not saved, also after something was typed in it and removed again.

Serves:

- [Stored configuration holds only known, valid keys](api.md#20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch)

Proven by:

- `ui/src/areas/settings/Config.test.tsx`
- `ui/src/areas/settings/Navidrome.test.tsx`

<a id="20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-"></a>

## Every control is found by the words people use for it

Specification `20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-`, version 4

Settings has one search over all controls. It finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once); every word must match, in any order.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)
- [What a page shows is in its address, so any area can link to it](requirements.md#20261224-111054-the-open-tab-is-in-the-address)

Proven by:

- `ui/src/areas/Settings.test.tsx`
- `ui/src/lib/settingsSearch.test.ts`

<a id="20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls"></a>

## Home shows the pipeline as four steps, and what only a person can solve is listed apart

Specification `20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls`, version 8

The steps are Read files, Analyse, Prepare search and Write tags. Each says its state in words with real counts, added up over all libraries; while a step runs the ones after it wait, except Prepare search, which fills up while songs are analysed. Updating moods after a change is shown under Analyse, not as a step. What needs a person is listed with the button that solves it. Write tags is off, not waiting, in a library where Nomarr may not write.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)
- [The pipeline moves on by itself: a step starts when the step before it is done, also after a restart](workers.md#20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is)
- [Nomarr can always say where a library is in the pipeline](workers.md#20261225-230718-nomarr-can-always-say-where-a-library-is-in-the-pipeline)

Proven by:

- `ui/src/app/Shell.test.tsx`
- `ui/src/areas/home/Home.test.tsx`
- `ui/src/lib/pipelineSteps.test.ts`
- `ui/src/lib/textSearch.test.ts`

<a id="20261226-060352-in-the-search-box-a-and-al-take-one-word-or-several-in-quotes"></a>

## In the search box a: and al: take one word, or several in quotes

Specification `20261226-060352-in-the-search-box-a-and-al-take-one-word-or-several-in-quotes`, version 1

Everything else typed is searched for as text. A quote that is not closed yet counts to the end, because the search runs while the user types.

Serves:

- [A filter or folder listing returns exactly what was asked for](library.md#20261225-230648-a-filter-or-folder-listing-returns-exactly-what-was-asked-for)

Proven by:

- `ui/src/lib/songs.test.ts`

<a id="20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there"></a>

## New songs reach the Home map without moving the dots already there

Specification `20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there`, version 1

Songs that arrived since the last read are drawn as new dots and no other dot moves. The page asks for new points only while it is shown, and at most every 10 seconds.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `ui/src/areas/explore/mapData.test.ts`
- `ui/src/areas/explore/mapDots.test.ts`
- `ui/src/areas/home/LiveMap.test.tsx`

<a id="20261225-230801-the-map-on-home-rests-out-of-sight-and-starts-still-on-request"></a>

## The map on Home rests out of sight and starts still on request

Specification `20261225-230801-the-map-on-home-rests-out-of-sight-and-starts-still-on-request`, version 1

The map rests while it is out of sight and starts still for people who ask their system for less motion.

Serves:

- [An animation in the interface ends by itself](requirements.md#20261224-111040-the-ui-holds-still-for-people-who-ask-for-less-motion)
- [The interface holds still for people who ask for less motion](requirements.md#20261225-230658-the-interface-holds-still-for-people-who-ask-for-less-motion)

Proven by:

- `ui/src/areas/home/TurningMap.test.tsx`

<a id="20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive"></a>

## The map on Home turns to the right however it was dragged

Specification `20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive`, version 6

The map turns once every 30 seconds, each song in the colour of its strongest mood. A drag turns the map itself, while the axis it turns around stays where it is on the screen.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `ui/src/areas/home/TurningMap.test.tsx`

<a id="20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file"></a>

## The page says when it shows, searches or saves only a part

Intent `20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file`, version 2

When a playlist file holds fewer songs than were asked for, a list is cut to a limit, or songs cannot be found by search yet, the page says how many of all songs are covered.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Served by:

- [A box on the map gives an even spread of what lies in it](interface.md#20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/workflows/navidrome/test_preview_smart_playlist_wf.py`
- `ui/src/areas/explore/TextSearch.test.tsx`
- `ui/src/lib/downloadPlaylist.test.ts`
- `ui/src/ui/DownloadPlaylist.test.tsx`

<a id="20261225-080822-the-password-nomarr-generates-only-serves-to-choose-another-one"></a>

## The password Nomarr generates only serves to choose another one

Specification `20261225-080822-the-password-nomarr-generates-only-serves-to-choose-another-one`, version 1

On first start Nomarr makes a random admin password and writes it to the log once. It signs no one in: with it a person can only choose their own password. A log, or a copy of it, then holds nothing that opens Nomarr.

Serves:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)

Proven by:

- `tests/unit/interfaces/web/test_auth_if.py`
- `tests/unit/services/infrastructure/test_keys_svc.py`
- `ui/src/app/Login.test.tsx`

<a id="20261225-230801-the-points-of-the-map-are-read-again-if-the-map-was-drawn-again"></a>

## The points of the map are read again if the map was drawn again

Specification `20261225-230801-the-points-of-the-map-are-read-again-if-the-map-was-drawn-again`, version 1

When the map was drawn again since its points were read, the points are read again first.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `ui/src/areas/explore/MapResults.test.tsx`
