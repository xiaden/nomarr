# Research

[All specifications](README.md)

<a id="20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without"></a>

## A compared playlist is the best-ranked songs with no per-artist cap

Specification `20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without`, version 3

A compared playlist is the best-ranked songs with no per-artist cap; a short ranking gives a short playlist; songs with no title are never matched as repeats.

Serves:

- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/research/test_compare_comp.py`

<a id="20261221-073411-a-duel-shows-a-seed-and-two-different-songs-one-from-each-method-with-th"></a>

## A duel shows a seed and two different songs, one from each method

Specification `20261221-073411-a-duel-shows-a-seed-and-two-different-songs-one-from-each-method-with-th`, version 3

A duel shows a seed and two different songs, one from each method where they disagree, with mapping and kind of pick (top or outlier, chosen at random, both occurring) stored server-side; the same duel is offered until answered; an open duel whose songs no longer exist is replaced.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_duels.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`

<a id="20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached"></a>

## A research comparison hides method and tally until the target is reached

Intent `20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached`, version 1

Neither the method behind a choice nor any tally is shown before the target number of counted votes or an early reveal.

Served by:

- [Mood research compares whole-song and section-based mood rankings with A/B duels](research.md#20261221-061019-mood-research-compares-whole-song-and-section-based-mood-rankings-blindl)
- [Research mood rankings use stored calibrated patch scores and section-aware coverage](research.md#20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw)
- [A trial offers one seed and two playlists, one built by each method](research.md#20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden)
- [A compared playlist is the best-ranked songs with no per-artist cap](research.md#20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without)
- [A duel shows a seed and two different songs, one from each method](research.md#20261221-073411-a-duel-shows-a-seed-and-two-different-songs-one-from-each-method-with-th)
- [Duel picks are each method's outlier or best song outside the other's top](research.md#20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to)
- [Each duel question is answered a, b, both or neither and tallied by method and kind of pick](research.md#20261221-073411-each-duel-question-is-answered-a-b-both-or-neither-tallied-by-method-and)
- [The research verdict is an exact two-sided sign test counted per method](research.md#20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method)
- [Skips do not count toward the research target, and a revealed experiment ends](research.md#20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea)
- [Trial votes and settings outside their allowed values are refused](research.md#20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused)
- [Two songs' sections are compared by optimal transport weighted by section size](research.md#20261221-073411-two-songs-sections-are-compared-by-optimal-transport-weighted-by-section)
- [While mood duels are paused the mood-duel offer is refused as unavailable](research.md#20261221-073411-while-mood-duels-are-paused-the-mood-duel-offer-is-refused-as-unavailabl)
- [Building and loading a mood index preserves its identity, rejects incompatible data and cancels without publishing](research.md#20261222-023511-building-and-loading-a-mood-index-preserves-its-identity-rejects-incompa)

Proven by:

- `tests/unit/facades/test_research_moods.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`
- `tests/unit/interfaces/web/test_research_moods_if.py`

<a id="20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho"></a>

## A song's patch stream is segmented into sections by a similarity threshold

Specification `20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho`, version 2

Section segmentation (the research's temporal_global rule) cuts a stream of per-patch embeddings or head scores by a similarity threshold into contiguous sections: patches that are silent relative to the song's own level are dropped from members, short stray runs are absorbed into the surrounding section and counted but not used while longer runs split it, and a section's representative is an observed patch at its centre (medoid), none when empty; head score streams use the same rule.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/unit/components/ml/segmentation/test_segmentation_comp.py`

<a id="20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden"></a>

## A trial offers one seed and two playlists, one built by each method

Specification `20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden`, version 4

A trial offers one seed and two playlists built by whole-song and section similarity from the same seed under the same rules (equal length, with a default and a maximum set by constants in nomarr/helpers/constants; no per-artist cap); which side is which method is kept server-side. The same trial is offered until voted; without a section index there is nothing to compare (unavailable).

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)
- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_compare.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`

<a id="20261222-023511-building-and-loading-a-mood-index-preserves-its-identity-rejects-incompa"></a>

## Building and loading a mood index preserves its identity, rejects incompatible data and cancels without publishing

Specification `20261222-023511-building-and-loading-a-mood-index-preserves-its-identity-rejects-incompa`, version 2

Building and loading a mood index preserves its format and threshold identity and rejects incompatible index data; cancellation stops a build rather than publishing a partial result.

Serves:

- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_index_comp.py`

<a id="20261221-145533-clearing-research-deletes-every-experiment-its-votes-and-its-history-and"></a>

## Clearing research deletes every experiment, its votes and its history, and nothing else

Specification `20261221-145533-clearing-research-deletes-every-experiment-its-votes-and-its-history-and`, version 1

POST /api/web/research/clear deletes the Compare, Duels and Moods experiments with their votes, results and history, and answers 204. Library data, indexes, settings and Curate's kept results are untouched. Repeating it is harmless, and the next visit to a research tab starts a fresh experiment. The Research page offers it behind a confirmation.

Serves:

- [Research data and library data are cleared separately](requirements.md#20261221-145533-research-data-and-library-data-are-cleared-separately)

Proven by:

- `tests/unit/interfaces/web/test_research_if.py`
- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to"></a>

## Duel picks are each method's outlier or best song outside the other's top

Specification `20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to`, version 3

In an outlier duel each method's pick is, among its own top N songs, the one with the largest drop from its own rank to the other method's rank (a song the other method doesn't rank counts as one past that ranking's depth); in a top duel it is each method's best song outside the other's top depth. The two picks differ, and no duel exists for a seed when either method has no eligible pick.

Serves:

- [A generated playlist or mix lists each song once and leaves out its seed](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/research/test_duel_comp.py`

<a id="20261221-073411-each-duel-question-is-answered-a-b-both-or-neither-tallied-by-method-and"></a>

## Each duel question is answered a, b, both or neither and tallied by method and kind of pick

Specification `20261221-073411-each-duel-question-is-answered-a-b-both-or-neither-tallied-by-method-and`, version 4

Two questions (closer, rather hear next) are each answered a, b, both fit or neither fits, or the duel is skipped; both must be answered unless skipped; each question is tallied by method overall and per kind of pick; the target number of answered duels is within a bounded range (constants in nomarr/helpers/constants; else refused) and an early reveal ends the experiment and is kept in history by a new one.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_duels.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`
- `tests/unit/interfaces/web/test_research_moods_if.py`

<a id="20261221-061019-mood-research-compares-whole-song-and-section-based-mood-rankings-blindl"></a>

## Mood research compares whole-song and section-based mood rankings with A/B duels

Specification `20261221-061019-mood-research-compares-whole-song-and-section-based-mood-rankings-blindl`, version 4

The mood research experience compares whole-song mood scores with section-derived mood/share scores using A/B duels. Votes, skips, target progress, early reveal and experiment history already recorded stay persisted and reported. Research indices and scores are derived from stored outputs, calibrations and sections rather than re-analysing audio.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_moods.py`

<a id="20261223-224409-research-lists-only-experiments-and-work-on-models"></a>

## Research lists only experiments and work on models

Specification `20261223-224409-research-lists-only-experiments-and-work-on-models`, version 1

Research has the tabs for experiments and model work. Cut-offs shows in Expert only. Looking at the library itself (relations, embeddings, the map) belongs to Explore, and index maintenance to Settings.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/research/Research.test.tsx`

<a id="20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw"></a>

## Research mood rankings use stored calibrated patch scores and section-aware coverage

Specification `20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw`, version 4

Mood research must derive whole-song mood values from trimmed means of usable calibrated per-patch scores, and section values from the same calibrated streams grouped by active musicnn sections. Share values must follow the established per-head share rule, including sung-only handling where applicable, and silent/unusable patches must not contribute. Section profile similarity must account for section weights.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/ml/segmentation/test_head_share_comp.py`
- `tests/unit/components/ml/segmentation/test_ml_mood_index_comp.py`
- `tests/unit/components/ml/segmentation/test_segmentation_comp.py`

<a id="20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea"></a>

## Skips do not count toward the research target, and a revealed experiment ends

Specification `20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea`, version 3

Skips do not count toward the target number of votes; once the experiment is revealed it has ended and later votes and trials are refused; a new experiment keeps the finished one in history except one with only skips; an open trial whose songs no longer exist is replaced while voted trials stay.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_compare.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`

<a id="20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads"></a>

## The image's mood-head weights are derived from its own heads and reproduce them

Specification `20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads`, version 4

The image ships mood_head_weights.npz, derived at build time from the six musicnn mood heads the image itself ships, and never committed. The weights reproduce each head's probabilities within a tight tolerance fixed by the test. Beside them, mood_head_weights.json states the licence (CC BY-NC-SA 4.0 with its URL), credit to the Music Technology Group with the non-commercial notice, modified true, the changes made, and the SHA-256 of each head they were derived from.

Serves:

- [Every shipped fused graph states its licence, attribution and changes](analysis.md#20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`

<a id="20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method"></a>

## The research verdict is an exact two-sided sign test counted per method

Specification `20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method`, version 3

The verdict is an exact two-sided sign test over decided votes, with ties and skips left out, and votes are tallied per method (sections versus whole song), not per side.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/research/test_compare_comp.py`

<a id="20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused"></a>

## Trial votes and settings outside their allowed values are refused

Specification `20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused`, version 3

Votes are a, b, same or skip; votes outside that set, an unknown trial id, or settings outside limits (target votes below the minimum, length above 100) are refused.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_compare.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`

<a id="20261221-073411-two-songs-sections-are-compared-by-optimal-transport-weighted-by-section"></a>

## Two songs' sections are compared by optimal transport weighted by section size

Specification `20261221-073411-two-songs-sections-are-compared-by-optimal-transport-weighted-by-section`, version 4

Two songs' sections are matched by transport with capacities equal to the sections' weights (entropic, solved within a small tolerance of the exact answer), so similarity is the weight of the seed that is actually matched; a song is fully similar to itself.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/ml/segmentation/test_section_transport_comp.py`

<a id="20261221-073411-while-mood-duels-are-paused-the-mood-duel-offer-is-refused-as-unavailabl"></a>

## While mood duels are paused the mood-duel offer is refused as unavailable

Specification `20261221-073411-while-mood-duels-are-paused-the-mood-duel-offer-is-refused-as-unavailabl`, version 4

While mood duels are paused (they rest on a cut-off that has not been validated) the mood-duel offer is refused as unavailable and no duel is stored.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_moods.py`
