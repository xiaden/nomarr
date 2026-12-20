# Calibration System Troubleshooting

## Overview

This guide explains common questions and potential confusion points when working with the per-label calibration system.

**How the pieces fit.** ML analysis stores each head's raw per-segment output stream (`ml_output_streams`); nothing re-runs the models after that. Calibration generation pools each song's stream (`pool_output_stream`, a 10% trimmed mean) and takes the library's p5/p95 per head output. Applying calibration re-decides every song's moods from the stored streams: rescale with p5/p95, then the head's tier thresholds. So a calibration change, or a threshold change, reaches every song without a rescan. Generation sends songs back to `not_calibrated` whenever the global calibration version changes.

**Tier thresholds are per head.** Each classification head has its own cut-offs (loose / regular / strict on the calibrated score) and segment-variation caps, stored under the `head_thresholds` app setting and edited in Research → Calibration → Advanced (`/api/web/calibration/thresholds`). Heads without an entry use the defaults in `HeadThresholds` (0.6 / 0.75 / 0.8; caps 0.08 / 0.15 / 0.25), which were set deliberately strict from one collection and are meant to be tuned per head as head streams from more libraries are collected. Saving or resetting a head requeues every song and re-applies.

---

## Sample Count Interpretation

**Each label's calibration uses one sample per analysed song.** Both labels of a
binary head are calibrated independently from the same songs, so for a library of
N analysed songs every label has `n = N`, not `2 * N`.

- Each song has a pooled raw score for each label (`pool_output_stream`).
- Each label gets its own p5/p95, because the two labels' score distributions differ
  (a song at 0.85 for one label should be rescaled against that label's range).
- Mixing both labels into one histogram would hide the label-specific shape.

### Verification Query

```sql
-- Samples and p5/p95 per label for one head
SELECT state_data->>'head_name' AS head,
       state_data->>'label'     AS label,
       state_data->>'n'         AS n,
       state_data->>'p5'        AS p5,
       state_data->>'p95'       AS p95
FROM calibration_states
WHERE state_data->>'head_name' LIKE 'gender%'
ORDER BY label;
```

`n` should equal `SELECT COUNT(*) FROM songs` once every song is analysed.

---

## Calibration Row Count

There is one `calibration_states` row per label per head, so the total depends on
the installed head models. A binary head contributes 2 rows and a regression head 1.
The standard model set has 11 binary heads, which gives **22 rows**:

 | Head | Labels |
 | ---- | ------ |
 | `approachability_2c-discogs-effnet-1` | Fringe, Mainstream |
 | `danceability-msd-musicnn-1` | Easy dancing, Hard dancing |
 | `engagement_2c-discogs-effnet-1` | Atmospheric, Captivating |
 | `gender-msd-musicnn-1` | High-pitch vocal, Low-pitch vocal |
 | `mood_aggressive-msd-musicnn-1` | Aggressive, Not aggressive |
 | `mood_happy-msd-musicnn-1` | Happy, Not happy |
 | `mood_party-msd-musicnn-1` | Not party-like, Party-like |
 | `mood_relaxed-msd-musicnn-1` | Not relaxed, Relaxed |
 | `mood_sad-msd-musicnn-1` | Not sad, Sad |
 | `timbre-discogs-effnet-1` | Bright timbre, Dark timbre |
 | `voice_instrumental-msd-musicnn-1` | Has vocals, Instrumental only |

```sql
SELECT state_data->>'head_name' AS head, COUNT(*) AS labels
FROM calibration_states
GROUP BY 1
ORDER BY 1;
```

---

## Common Issues

### "Sample count seems too low"

Correct behavior: `n` is the number of songs, not songs times labels. Compare with
`SELECT COUNT(*) FROM songs;`.

### "The two labels of a head have different p5/p95"

Expected. Each label is calibrated on its own distribution; no fix needed.

### "Fewer calibration rows than expected"

1. A head model is not installed or not registered (check Research → Models).
2. Generation was interrupted (check `docker logs nomarr` for the calibration job).
3. No songs have been analysed for that head yet.

---

## Schema Reference

Table `calibration_states` (`nomarr/persistence/models/calibration_state.py`):

| Column | Type | Notes |
| --- | --- | --- |
| `id` | integer | primary key |
| `model_id` | text | foreign key to `ml_models.id` |
| `state_data` | JSONB | one label's calibration, see below |
| `updated_at` | bigint | epoch ms |

`state_data` for one label:

```json
{
  "head_name": "danceability-msd-musicnn-1",
  "label": "Easy dancing",
  "n": 46464,
  "p5": 0.0238,
  "p95": 0.9999,
  "histogram": {"lo": 0.0, "hi": 1.0, "bins": 10000, "bin_width": 0.0001},
  "histogram_bins": [{"val": 0.0, "count": 182}],
  "underflow_count": 0,
  "overflow_count": 0,
  "calibration_def_hash": "..."
}
```

Calibration history is kept in `calibration_history`.

---

## Development Workflow

### Regenerating calibration

Use the UI (Research → Calibration), or the API with a session token:

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8356/api/web/authentication/login \
  -H 'Content-Type: application/json' -d '{"password":"<admin_password>"}' | jq -r .session_token)

curl -X POST -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8356/api/web/calibration/histogram/start
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8356/api/web/calibration/status
```

Generation runs as a background job (`calibration_generate`) on
`LibraryPipelineService`; apply (`/api/web/calibration/apply/start`) re-decides every song's moods.
Calibration generation can take a while on large libraries, so use generous timeouts.

---

## Related Files

- **Calibration state component:** [nomarr/components/ml/calibration/ml_calibration_state_comp.py](../../nomarr/components/ml/calibration/ml_calibration_state_comp.py)
- **Workflow orchestration:** [nomarr/workflows/calibration/generate_calibration_wf.py](../../nomarr/workflows/calibration/generate_calibration_wf.py)
- **API endpoints:** [nomarr/interfaces/api/web/calibration_if.py](../../nomarr/interfaces/api/web/calibration_if.py)
- **Web UI:** [ui/src/areas/research/Calibration.tsx](../../ui/src/areas/research/Calibration.tsx)
