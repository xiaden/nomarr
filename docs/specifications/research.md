# Research

[All specifications](README.md)

<a id="20261225-230613-a-blind-trial-does-not-show-which-side-is-which-method"></a>

## A blind trial does not show which side is which method

Intent `20261225-230613-a-blind-trial-does-not-show-which-side-is-which-method`, version 1

Which side is which method is kept on the server.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/facades/test_research_compare.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`

<a id="20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to"></a>

## A duel shows the songs the two methods disagree about most

Specification `20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to`, version 5

Songs both methods like say nothing about which is better. In an outlier duel each method's pick is, among its own top songs, the one with the largest drop from its own rank to the other method's; in a top duel it is each method's best song outside the other's top. No duel exists for a seed when either method has no eligible pick.

Serves:

- [A generated playlist or mix lists each song once](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)
- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)
- [A generated playlist or mix leaves out its seed](playlists.md#20261225-230638-a-generated-playlist-or-mix-leaves-out-its-seed)

Proven by:

- `tests/unit/components/research/test_duel_comp.py`
- `tests/unit/facades/test_research_duels.py`

<a id="20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-"></a>

## A label's share of a song is measured in the way each head was found to work best

Specification `20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-`, version 5

This is a research reading and is not written to songs. A head's per-patch scores are cut by the embedding's sections, by the head's own sections, or for gender by the patches with singing. Silence never counts, and a song with nothing audible or sung has no share.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)
- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/unit/components/ml/segmentation/test_head_share_comp.py`
- `tests/unit/components/ml/segmentation/test_ml_mood_index_comp.py`
- `tests/unit/components/ml/segmentation/test_segmentation_comp.py`

<a id="20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached"></a>

## A research comparison hides method and tally until the target is reached

Intent `20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached`, version 1

Neither the method behind a choice nor any tally is shown before the target number of counted votes or an early reveal.

Served by:

- [A song is cut into sections by a running centre that forgives short strays](research.md#20261125-060722-per-patch-temporal-segmentation-uses-the-research-defined-running-centro)
- [A label's share of a song is measured in the way each head was found to work best](research.md#20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-)
- [A duel shows the songs the two methods disagree about most](research.md#20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to)
- [The verdict is an exact sign test that leaves out ties and skips](research.md#20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method)
- [Two songs' sections are compared by optimal transport weighted by section size](research.md#20261221-073411-two-songs-sections-are-compared-by-optimal-transport-weighted-by-section)
- [A blind trial does not show which side is which method](research.md#20261225-230613-a-blind-trial-does-not-show-which-side-is-which-method)

Proven by:

- `tests/unit/facades/test_research_compare.py`
- `tests/unit/facades/test_research_duels.py`
- `tests/unit/facades/test_research_moods.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`
- `tests/unit/interfaces/web/test_research_moods_if.py`

<a id="20261125-060722-per-patch-temporal-segmentation-uses-the-research-defined-running-centro"></a>

## A song is cut into sections by a running centre that forgives short strays

Specification `20261125-060722-per-patch-temporal-segmentation-uses-the-research-defined-running-centro`, version 4

Comparing each patch with the one before misses slow changes, and comparing without tolerance breaks a section at every drum fill. Each patch is compared with the running centre of the current section; at most three patches outside the threshold are absorbed without moving the centre when the song returns, otherwise a new section starts there. A section is represented by a patch at its centre that exists (the medoid). The thresholds are research constants, 0.60 for effnet and 0.55 for musicnn, from the section-uniqueness sweep. A patch counts as audible when it is no more than 30 dB below the song's median and at least -60 dBFS.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/ml/segmentation/test_segmentation_comp.py`

<a id="20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden"></a>

## A trial's two playlists follow the same rules and have no per-artist cap

Specification `20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden`, version 6

Both playlists have the same seed and length, so only the method differs. A cap per artist pushed both lists deep into their rankings and made both worse.

Serves:

- [A generated playlist or mix lists each song once](playlists.md#20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed)

Proven by:

- `tests/unit/components/research/test_compare_comp.py`

<a id="20261224-131634-research-data-and-library-data-are-cleared-separately"></a>

## Research data and library data are cleared separately

Intent `20261224-131634-research-data-and-library-data-are-cleared-separately`, version 1

Clearing library data keeps research votes and Curate's kept results, and research has its own clear that deletes research data and nothing else.

Proven by:

- `tests/unit/interfaces/web/test_research_if.py`
- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261224-131849-songs-get-whole-song-mood-tiers-and-mood-shares-stay-out-until-one-makes"></a>

## Songs get whole-song mood tiers, and mood shares stay out until one makes better playlists

Specification `20261224-131849-songs-get-whole-song-mood-tiers-and-mood-shares-stay-out-until-one-makes`, version 1

Nomarr does not store or show per-song mood shares ("this song is 38% happy"). A share reading may be added only after it beats the whole-song mood on playlist outcomes, in every mood it is offered for. It would be computed from a head's raw per-patch scores over the song's audible patches, with no threshold, tier cut-off or calibration scale deciding what counts.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

<a id="20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads"></a>

## The mood mix's weights are derived from the shipped heads at image build

Specification `20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads`, version 5

They are never committed, so they cannot fall behind the heads. The build fails when a head does not hold the weights it is expected to.

Serves:

- [Every model file Nomarr changes or derives states its licence, attribution and changes](analysis.md#20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes)
- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`

<a id="20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method"></a>

## The verdict is an exact sign test that leaves out ties and skips

Specification `20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method`, version 4

With a few dozen votes an approximation is not good enough. Votes are tallied per method, not per side, and the test is two-sided.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/research/test_compare_comp.py`
- `tests/unit/facades/test_research_duels.py`

<a id="20261221-073411-two-songs-sections-are-compared-by-optimal-transport-weighted-by-section"></a>

## Two songs' sections are compared by optimal transport weighted by section size

Specification `20261221-073411-two-songs-sections-are-compared-by-optimal-transport-weighted-by-section`, version 5

Matching each section to its best partner would let a small part of one song count for all of the other. Each section can give and take only its share of the song, so similarity is the weight of the seed that is actually matched. It is solved by entropic iterations within a small tolerance of the exact answer.

Serves:

- [A research comparison hides method and tally until the target is reached](research.md#20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_index_comp.py`
- `tests/unit/components/ml/segmentation/test_section_transport_comp.py`
- `tests/unit/components/ml/segmentation/test_segmentation_comp.py`
