# The web pages

[All specifications](README.md)

<a id="20261224-111054-a-failed-calibration-is-shown-as-failed-with-its-reason"></a>

## A failed calibration is shown as failed, with its reason

Intent `20261224-111054-a-failed-calibration-is-shown-as-failed-with-its-reason`, version 1

Home shows a failed calibration as failed, with the reason, and not as waiting.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)
- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/lib/stage.test.ts`

<a id="20261224-111054-a-page-part-that-fails-shows-a-reload-button"></a>

## A page part that fails shows a Reload button

Intent `20261224-111054-a-page-part-that-fails-shows-a-reload-button`, version 1

When part of the page cannot be drawn, it shows a message with a Reload button instead of a blank page.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/app/ErrorBoundary.test.tsx`

<a id="20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map"></a>

## A playlist can be made from a box or a line drawn on the library map

Specification `20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map`, version 1

In Area a person drags a box and gets the songs whose dots lie inside, whichever corner the drag began from. In Line they give a start and an end and get songs from one to the other in even steps. A list from an area is spread evenly over everything the box holds; no list holds a song twice. The page says how many songs the box holds and how many the playlist takes, up to 200, and names only those; titles are asked for in batches of at most 200. An empty box asks for a bigger one. The playlist has the order shown. When the map was drawn again since its points were read, the list is not shown and the points are read again. Both can be drawn with the keyboard: arrow keys move a cross, Enter sets a point, Escape clears.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/explore/MapCanvas.test.tsx`
- `ui/src/areas/explore/MapResults.test.tsx`
- `ui/src/areas/explore/mapPick.test.ts`

<a id="20261224-001016-an-area-with-no-songs-to-work-with-says-why-it-is-empty-and-links-to-hom"></a>

## An area with no songs to work with says why it is empty and links to Home

Specification `20261224-001016-an-area-with-no-songs-to-work-with-says-why-it-is-empty-and-links-to-hom`, version 1

While no library holds a song (none is added, or none has been read), Explore, Curate and Make a mix show one sentence that says why the area is empty and a link to Home, in place of their tabs, lists and forms. They show their normal content as soon as one library holds a song. While Nomarr does not know yet they do not call the library empty.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/ui/NoMusicYet.test.tsx`

<a id="20261224-111040-changing-a-library-s-write-mode-asks-first"></a>

## Changing a library's write mode asks first

Intent `20261224-111040-changing-a-library-s-write-mode-asks-first`, version 1

Changing a library's write mode says what will be written and asks for confirmation; cancelling changes nothing.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/home/WriteModeConfirm.test.tsx`

<a id="20261223-224409-every-song-list-offers-the-same-download-playlist"></a>

## Every song list offers the same Download playlist

Specification `20261223-224409-every-song-list-offers-the-same-download-playlist`, version 2

A name and one button save an .m3u file on the device; nothing is sent to Navidrome, and the text says so. After the download the page names the file and says it went to this device. The name follows the list until the person types their own. A playlist file takes at most 200 songs: a longer list sends the first 200 and says how many were left off.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/explore/TextSearch.test.tsx`
- `ui/src/copy/songMix.test.tsx`
- `ui/src/lib/downloadPlaylist.test.ts`
- `ui/src/ui/DownloadPlaylist.test.tsx`

<a id="20261224-111054-explore-says-when-a-search-covers-only-part-of-the-library"></a>

## Explore says when a search covers only part of the library

Intent `20261224-111054-explore-says-when-a-search-covers-only-part-of-the-library`, version 1

While songs are missing from text search, or could not be read, the page says how many of all songs can be found.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `ui/src/areas/explore/TextSearch.test.tsx`

<a id="20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls"></a>

## Home shows the pipeline as five steps that each open to their controls

Specification `20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls`, version 3

Home has a status line and five steps in order: Read files, Analyse, Calibrate, Write tags, Prepare search. Each step says its state in words with real counts, added up over all libraries; while a step runs the ones after it wait. A step opens to a short explanation and its controls, with one named set for each library when there are several. What only a person can solve is listed as needing them, with the button that solves it: files that could not be written, a stopped Prepare search, a library that was never read. Write tags is off, not waiting, in a library where Nomarr may not write. Edits from Curate that are not in the files yet are said on Write tags, and Write now writes them through the one commit call; the write button names what it writes when that is one kind of thing. The line under the choice of when to write says what happens as it is set now. Links to make a mix, find a song and check things show from the moment one song has been listened to, whatever the steps are doing. With no library Home asks where the music is. The top bar has five areas and the Settings gear, and its activity line names the running step as Home does.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/app/Shell.test.tsx`
- `ui/src/areas/home/Home.test.tsx`
- `ui/src/lib/pipelineSteps.test.ts`

<a id="20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-"></a>

## Map colours follow the genre family list setting and the strongest mood tier a song carries

Specification `20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-`, version 4

Colour by strongest mood is the default. It gives each song one of five moods (happy, party-like, aggressive, sad, relaxed: MAP_MOODS): the one in which its score ranks highest in the library, not the one with the highest score, because some moods score high for every song and would take the whole map. A song with no mood score has no mood colour. The more pronounced the mood, the more solid the dot. Picking a mood or a family in the legend fades every other dot, which keeps its colour. Mood colours are chosen per theme so that every pair stays apart for colour-blind viewers. Colour by genre gives each song the family of the first of its genre tags (in the order the file lists them) that joins a family of the pp_genre_families setting, the grouping genre mixes use (a tag joins by keyword, or by the family its songs otherwise carry); songs with no genre, or only genres outside every family, are Other. Colour by mood gives each song the strongest tier it carries for the chosen mood across nom:mood-strict, nom:mood-regular and nom:mood-loose (tiers are inclusive, so the highest tier found wins), and 0 when it carries none. The moods offered are the ones present in those tags, most common first. A request for colours is answered from the colours at hand; changed tags are looked for in the background, at most once a minute, and show on a later request.

Serves:

- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `tests/characterization/pg_schema/test_tag_values_by_song_pg.py`
- `tests/unit/facades/test_library_map.py`
- `ui/src/areas/explore/mapDots.test.ts`
- `ui/src/areas/explore/moods.test.ts`

<a id="20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-"></a>

## Settings has one address for each section and a search that finds every control

Specification `20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-`, version 2

The section shown is the one in the address, so other areas can link to a section or to one control, and a link to a folded control opens its fold. Search finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once, calibrate for both calibration controls); every word must match, in any order, and an empty search finds nothing. Every control the pipeline steps show on Home is also in Settings, except those that act on one moment (writing now, and choosing who wins for changed files). The ids of the Navidrome and Indexes sections do not change, because other areas link to them.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/Settings.test.tsx`
- `ui/src/lib/settingsSearch.test.ts`

<a id="20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak"></a>

## The Explore text search takes a description, lists matching songs, and makes a playlist from them, in three depths

Specification `20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak`, version 2

Explore has one search box for a description. Results are a list of songs with their score. The list can be downloaded as a playlist like every other song list. A short explanation says the search matches the sound to the words and can be wrong. Power tools set how many results and combine the search with the filters Explore already has. While vectors are still being made the page says how far that is and links to the step on Home, instead of showing an empty list. UI text lives in ui/src/copy.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `ui/src/areas/explore/TextSearch.test.tsx`

<a id="20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive"></a>

## The live map on Home shows songs as they arrive

Specification `20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive`, version 3

Home draws the library map in space, each song in the colour of its strongest mood, turning to the right once every 30 seconds. It can be dragged, stopped and started; a drag turns the map itself and the side facing the viewer follows the pointer, while the axis it turns around stays where it is on the screen, so it goes on turning to the right however it was dragged. A legend singles out one mood. It rests while it is out of sight and starts still for people who ask their system for less motion; a browser that cannot draw it turning shows it still. It reads the points once, then again only when the count or the layout changed, at most every 10 seconds, and not while the page is hidden. Songs that arrived since the last read are drawn as new dots and no other dot moves; new songs are found by comparing the dots, not by their place in the list. Moods are read with the whole map only, not for each arrival. A layout that was drawn again shows whole, with nothing marked as new. Without a map Home says how many songs one needs; while it is built it shows progress; when that failed it says why.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/explore/mapData.test.ts`
- `ui/src/areas/explore/mapDots.test.ts`
- `ui/src/areas/home/LiveMap.test.tsx`
- `ui/src/areas/home/TurningMap.test.tsx`

<a id="20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file"></a>

## The page says when songs were left out of a playlist file

Intent `20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file`, version 1

When a playlist file holds fewer songs than were asked for, the page says how many are in it.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/ui/DownloadPlaylist.test.tsx`

<a id="20261223-054122-the-song-panel-lists-a-song-s-musicbrainz-ids-each-linking-to-musicbrain"></a>

## The song panel lists a song's MusicBrainz IDs, each linking to musicbrainz.org

Specification `20261223-054122-the-song-panel-lists-a-song-s-musicbrainz-ids-each-linking-to-musicbrain`, version 1

The song panel in Explore shows a MusicBrainz section when the song carries identifiers: one row per recording, artist, release, release group and work ID, each a link that opens musicbrainz.org/<entity>/<id> in a new tab. A song with none shows no section. Nothing is fetched from MusicBrainz.

Serves:

- [A song's MusicBrainz IDs are source metadata read from its own file](requirements.md#20261223-054046-a-song-s-musicbrainz-ids-are-source-metadata-read-from-its-own-file)

Proven by:

- `ui/src/lib/musicbrainz.test.ts`

<a id="20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs"></a>

## The UI shows only the result for the current inputs

Intent `20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs`, version 1

A superseded response is dropped rather than replacing the displayed result, and real errors are shown.

Served by:

- [A result list says what it was made from](playlists.md#20261224-111054-a-result-list-says-what-it-was-made-from)
- [Tag curation keeps the user's selection and reports failed mutations](curate.md#20261221-061057-tag-curation-keeps-the-user-s-selection-and-reports-failed-mutations)

Proven by:

- `ui/src/areas/curate/undo.test.tsx`
- `ui/src/lib/songs.test.ts`
