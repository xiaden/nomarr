# Vector Stores

Nomarr stores all track embeddings in a single PostgreSQL `embeddings` table,
addressed by a `backbone_id` column. There is no hot/cold table split:

- Fresh writes are inserted with `tier='hot'`; draining a backbone (`drain_hot_to_cold`) flips rows to `tier='cold'`
- ANN search reads cold rows only, through the per-backbone partial HNSW index
- Backbone ids in a standard install are `effnet` and `musicnn`

The persistence API is intent-facade based: embeddings are reached through the `db.ml` facade, never by table name from higher layers.

---

## Per-patch embedding streams

Each analysis also stores the backbone's whole per-patch stream in `ml_embedding_streams`, one row per (song, backbone), in the same transaction as the song's head streams and pooled vector (ADR-038: the stream is the source of truth). Embeddings are little-endian float16 `[n_patches, embed_dim]`. `loudness_db` holds one float16 RMS level (dBFS) per patch, so silence can be decided at segmentation time rather than at analysis. `patch_seconds` and `hop_seconds` give each patch's span: effnet 2.048 s every 1.488 s, musicnn 2.992 s every 2.048 s. Patch counts match the head streams in `ml_output_streams`.

Size is about 346 KB per song for effnet and 39 KB for musicnn, roughly 3.8 GB per 10,000 songs. Read a stream with `db.ml.get_embedding_stream(song, backbone)` and decode it with `ml_embedding_stream_comp.stream_embeddings` / `stream_loudness_db`. The pooled vectors in `embeddings` are still computed at analysis time; deriving them from the stored stream (re-segmentation without re-analysis) is the next step.

## Library map

Explore's Library map lays one backbone's cold vectors out on a plane. It is a cache, so Nomarr builds and keeps it
current itself (`services/library_map_svc.py`); it can be rebuilt from Settings -> Search indexes.

- Tables: `library_map_layouts` (one row per backbone: algorithm, parameters, what the algorithm needs to place new
  songs, mapping to the unit square, counts, revision) and `library_map_points` (x, y per song and backbone; a point
  goes with its song).
- The layout is UMAP on sound only (`ml_umap_layout_comp.py`, numpy and scipy): it starts from the plane of the two
  principal axes and pulls each song towards its 49 closest songs. Quality on 46,500 songs, as the share of a song's 10
  and 100 closest songs that are also its closest on the map: 14.8% and 22.8%. The drawing takes one to three minutes
  of one core, after the neighbour search, and about 300 MB.
- A new song goes beside the fitted song it sounds most like, found on 64 principal axes (stored as 16-bit floats, about
  6 MB for 46,500 songs). Averaging 5 to 49 matches was measured and keeps fewer true neighbours.
- Algorithms are registered by name in `ml_library_map_comp.LAYOUT_ALGORITHMS`. A stored layout whose algorithm is not
  registered is rebuilt by itself.
- Upkeep: no layout starts one background build; songs that gained a vector are placed (no point moves);
  when placed plus removed songs reach `LIBRARY_MAP_REBUILD_FRACTION` of the songs it was fitted on, a rebuild starts.
- API (`/api/web/library-map`): `status`, `build`, `points`, `colours/genre`, `colours/mood`, `moods`, `songs`.

## Schema

The schema lives in the Alembic baseline, `alembic/versions/001_current_schema_baseline.py`.

All embeddings live in a single `embeddings` table, addressed by a
`backbone_id` column and a `tier` column (`hot` / `cold`). There are no
per-backbone tables.

The `embedding` column is a dimensionless `halfvec`, because backbones differ
in size (effnet 1280, musicnn 200). Each backbone gets its own partial HNSW
index, `ix_embeddings_cold_hnsw_<backbone>`, on `embedding::halfvec(dim)` over
cold-tier rows (`m=16`, `ef_construction=200`, cosine ops). `VectorRepo`
creates it the first time the backbone is drained to cold, and ANN queries
cast the column to the query's dimension so they use it.
`db.ml.index_backbone_embeddings(backbone)` drains a backbone's hot embeddings to cold and
returns the number of rows moved; `db.ml.rebuild_vector_index(backbone)` reindexes
(or creates) that backbone's index.

---

## Key Components

| Layer | Responsibilities |
| --- | --- |
| Components / Persistence | Single `embeddings` table (addressed by `backbone_id`) via the `db.ml` intent facade; `components/ml/vectors/` |
| Workflows | `promote_and_rebuild_workflow` (drain, rebuild) and `idle_promotion_vectors_workflow` (runs when all workers are idle) in `workflows/platform/` |
| Facades | `VectorSearchFacade` (cold-only search + fallback reads), `VectorMaintenanceFacade` (promote + stats) |
| Interfaces | `/api/web/vector/*` (`backbone`, `search`, `track`, `stats`, `promote`, `rebuild-index`) |

```text
[ ML Workers ] --insert (hot)--> [ embeddings (by backbone_id, tier) ] --drain--> cold, indexed --search--> [ API Clients ]
```
