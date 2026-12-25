# Calibration and Mood Updates

## Overview

This page explains how raw model scores become mood tiers, and what to check when moods look wrong or an update does not finish.

**How the pieces fit.** ML analysis stores each head's raw per-segment output stream (`ml_output_streams`); nothing re-runs the models after that. Nomarr ships a 5th and a 95th percentile (p5, p95) for every label of its own heads, in `nomarr/helpers/constants/calibration.py`, measured on 46,668 songs. They are fixed in the release. A song's stream is pooled (`pool_output_stream`, a 10% trimmed mean), rescaled so that p5 is 0 and p95 is 1 (scores outside are clamped), and the label's own cut-offs then decide its tier. The analysis of a song does all of this and stores the moods and scores with it. A head Nomarr ships no percentiles for gets no moods and no scores.

**A mood update decides every song's moods again.** It reads the stored streams, so it needs no audio and no rescan. It starts by itself after startup when the calibration version changed, and after a change of a label's cut-offs. It shows under Analyse on Home as **Updating moods**.

**Calibration version.** The version is a hash of the shipped percentiles and cut-offs, the labels of the heads and the format of the mood tags. It is stored in the app settings (`calibration_version`) and, per song, with the moods the song was decided with. At every start, after the models are registered, Nomarr compares the stored version with the current one. When they differ, every analysed song goes back to `not_calibrated`, and the mood update decides it again. A new database has no moods yet and queues nothing.

**Cut-offs are per label.** Each label has its own loose, regular and strict cut-off on the rescaled score, and its tier is the highest one its score reaches (equal counts as reached). How much the score varies along the song does not matter. The shipped cut-offs are in `SHIPPED_CUTOFFS` (`nomarr/helpers/constants/calibration.py`). Someone can change them in Research → Cut-offs (Expert mode), per label (`/api/web/calibration/thresholds/{head_name}/{output_index}`); those are stored under the `head_thresholds` app setting as `{head: {"<output index>": {loose, regular, strict}}}`, by output index so that renaming a label keeps them. Saving or resetting a label sends every song back to `not_calibrated` and starts a mood update. Saving is refused with `409` while an update runs. Within a head, if both labels reach a tier (possible only with cut-offs somebody lowered), the stronger one is kept. Each head decides by itself, so a song can carry two different moods, such as Happy and Sad.

---

## Reading the Shipped Values

`GET /api/web/calibration` returns the release, the number of songs the values were measured on, and one entry per label: `head`, `label`, `p5`, `p95` and `spread` (the count of songs in equal steps of the raw score from 0 to 1). Research → Score charts draws the same data.

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8356/api/web/authentication/login \
  -H 'Content-Type: application/json' -d '{"password":"<admin_password>"}' | jq -r .session_token)

curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8356/api/web/calibration | jq '.release, .songs, (.outputs | length)'
```

The standard model set has 9 binary heads, which gives 18 outputs:

 | Head | Labels |
 | ---- | ------ |
 | `approachability_2c-discogs-effnet-1` | Not mainstream, Mainstream |
 | `engagement_2c-discogs-effnet-1` | Not captivating, Captivating |
 | `gender-msd-musicnn-1` | High-pitch vocal, Low-pitch vocal |
 | `mood_aggressive-msd-musicnn-1` | Aggressive, Not aggressive |
 | `mood_happy-msd-musicnn-1` | Happy, Not happy |
 | `mood_party-msd-musicnn-1` | Not party-like, Party-like |
 | `mood_relaxed-msd-musicnn-1` | Not relaxed, Relaxed |
 | `mood_sad-msd-musicnn-1` | Not sad, Sad |
 | `voice_instrumental-msd-musicnn-1` | Has vocals, Instrumental only |

---

## Common Issues

### "The two labels of a head have different p5/p95"

Expected. Each label has its own distribution, so each has its own percentiles.

### "Fewer outputs than expected"

1. A head model is not installed or not registered (check Research → Models).
2. A head you added yourself: Nomarr ships no percentiles for it, so it gets no moods and no scores.

### "A song has no moods"

1. The song is not analysed yet (Home → Analyse).
2. Its moods could not be stored: Home shows **Moods could not be updated** under Needs you, with the reason. Fix the cause and press **Update moods** under Analyse.
3. No label reached a tier. In Explore, **Why these moods?** in the song's panel shows its scores against the cut-offs.

### "Moods did not change after I changed a cut-off"

Saving a head's cut-offs starts a mood update. Watch **Updating moods** on Home. Files are rewritten afterwards only if the library writes tags automatically; otherwise press **Write** under Write tags.

---

## Development Workflow

### Changing the shipped values

Change `SHIPPED_PERCENTILES` and `SHIPPED_SPREAD` in `nomarr/helpers/constants/calibration.py` and raise `CALIBRATION_RELEASE`. The cut-offs in `SHIPPED_CUTOFFS` are recomputed together with the percentiles, from the same songs: take the songs whose rescaled score is 0.5 or more; strict is the score most of them have (1.0, the top of the scale), regular is the median of the scores below strict, loose the median of those below regular. The version hash changes, and the next start queues every song for a mood update. Do not change the values without the maintainer's sign-off.

### Running a mood update by hand

Use the UI (Home → Analyse → Update moods), or the API with a session token:

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8356/api/web/calibration/apply/start
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8356/api/web/calibration/apply/status
```

The update runs as a background job (`calibration_apply`) on `LibraryPipelineService`. The status reports `total_files`, `completed_files`, the result, an error if there is one, and `mood_changes`: for each mood and tier, the count of songs before and after.

---

## Related Files

- **Shipped values:** [nomarr/helpers/constants/calibration.py](../../nomarr/helpers/constants/calibration.py)
- **Rescaling and version:** [nomarr/components/ml/calibration/ml_calibration_comp.py](../../nomarr/components/ml/calibration/ml_calibration_comp.py)
- **Version refresh and cut-offs:** [nomarr/components/ml/calibration/ml_calibration_state_comp.py](../../nomarr/components/ml/calibration/ml_calibration_state_comp.py)
- **Mood update workflow:** [nomarr/workflows/calibration/apply_calibration_wf.py](../../nomarr/workflows/calibration/apply_calibration_wf.py)
- **API endpoints:** [nomarr/interfaces/api/web/calibration_if.py](../../nomarr/interfaces/api/web/calibration_if.py)
- **Web UI:** [ui/src/areas/research/Calibration.tsx](../../ui/src/areas/research/Calibration.tsx)
