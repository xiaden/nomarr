# Vector Stores

Nomarr stores all track embeddings in a single PostgreSQL `embeddings` table,
addressed by a `backbone_id` column. There is no hot/cold table split:

- **Single table** receives fresh writes and serves ANN search
- The former hot/cold collection pair was removed with the ArangoDB → PostgreSQL migration

The live persistence API is intent-facade based. The former `nomarr/persistence/collections.py` templates, `Builder` wiring, and runtime `db.register(resolved_name, template_name)` registration were removed with the ArangoDB → PostgreSQL migration: all embeddings now live in a single PostgreSQL `embeddings` table, addressed by `backbone_id` through the `db.ml` facade (see `nomarr/persistence/PERSISTENCE.md` §8).

---

## Per-patch embedding streams

Each analysis also stores the backbone's whole per-patch stream in `ml_embedding_streams`, one row per (song, backbone), in the same transaction as the song's head streams and pooled vector (ADR-038: the stream is the source of truth). Embeddings are little-endian float16 `[n_patches, embed_dim]`. `loudness_db` holds one float16 RMS level (dBFS) per patch, so silence can be decided at segmentation time rather than at analysis. `patch_seconds` and `hop_seconds` give each patch's span: effnet 2.048 s every 1.488 s, musicnn 2.992 s every 2.048 s. Patch counts match the head streams in `ml_output_streams`.

Size is about 346 KB per song for effnet and 39 KB for musicnn, roughly 3.8 GB per 10,000 songs. Read a stream with `db.ml.get_embedding_stream(song, backbone)` and decode it with `ml_embedding_stream_comp.stream_embeddings` / `stream_loudness_db`. The pooled vectors in `embeddings` are still computed at analysis time; deriving them from the stored stream (re-segmentation without re-analysis) is the next step.

## Migration Path (Alembic)

Schema is versioned via Alembic migrations in `alembic/versions/` (e.g.
`001_current_schema_baseline.py`).

All embeddings live in a single `embeddings` table, addressed by a
`backbone_id` column. There is no hot/cold split — no per-backbone
`vectors_track_hot__*` / `vectors_track_cold__*` tables. The former
`nomarr/migrations/V007_split_vectors_hot_cold.py` does not exist.

The `embedding` column is a dimensionless `halfvec`, because backbones differ
in size (effnet 1280, musicnn 200). Each backbone gets its own partial HNSW
index, `ix_embeddings_cold_hnsw_<backbone>`, on `embedding::halfvec(dim)` over
cold-tier rows (`m=16`, `ef_construction=200`, cosine ops). `VectorRepo`
creates it the first time the backbone is drained to cold, and ANN queries
cast the column to the query's dimension so they use it.
`index_backbone_embeddings` drains a backbone's hot embeddings to cold and
returns the number of rows moved; `rebuild_vector_index(backbone)` reindexes
(or creates) that backbone's index.

---

## Key Components

| Layer | Responsibilities |
| --- | --- |
| Components / Persistence | Single `embeddings` table (addressed by `backbone_id`) via the `db.ml` intent facade |
| Workflows | `promote_and_rebuild_workflow` orchestrates drain, rebuild, and convergence checks |
| Services | `VectorSearchFacade` (cold-only search + fallback reads), `VectorMaintenanceFacade` (promote + stats) |
| Interfaces | `/api/web/vector/*` exposes search and maintenance endpoints |

Subsequent sections describe operational guidance, search semantics, and upgrade
paths for existing deployments.

```text
[ ML Workers ] --upsert--> [ embeddings (single table, by backbone_id) ] --search--> [ API Clients ]
```

---

## Runtime registration

Runtime vector collection registration was removed with the ArangoDB → PostgreSQL migration. There are no `collections.py` templates, no `Builder` wiring, and no `db.register(...)`. All embeddings live in a single PostgreSQL `embeddings` table, addressed by a `backbone_id` column (e.g. `discogs_effnet`).

Vector access goes through the `db.ml` intent facade (`search_vectors`, `list_song_vectors`, `list_vector_collection_names`, `remove_song_vectors`, ...) over that single table.