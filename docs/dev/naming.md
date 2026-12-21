# Naming Standards

Naming conventions for facades, services, methods, DTOs, and modules.

These are conventions, not linter rules. Ruff, mypy and import-linter enforce
style, types and layer boundaries (see [QC System](qc.md)); names are checked in
review. See [architecture.md](architecture.md) for layer responsibilities.

---

## 1. Facades and services

Facades are the per-domain entry points that interfaces call. Services own
long-lived state or threads. The suffix tells you which.

| Kind | Class name | Location | Examples |
| --- | --- | --- | --- |
| Facade | `<Domain>Facade` | `nomarr/facades/` | `LibraryFacade`, `TaggingFacade`, `CalibrationFacade`, `NavidromeFacade`, `AnalyticsFacade`, `MLFacade`, `VectorSearchFacade`, `VectorMaintenanceFacade` |
| Service | `<Noun>Service` | `nomarr/services/` | `ConfigService`, `InfoService`, `HealthMonitorService`, `WorkerSystemService`, `BackgroundTaskService`, `LibraryPipelineService`, `FileWatcherService` |

Rules:

- Singular noun, describing the domain or concern (`LibraryFacade`, not `LibrariesFacade`).
- Do not use `Manager`, `Coordinator` or `Handler` for new classes.
- Services must not import facades or interfaces (enforced by import-linter).

---

## 2. Method names

Format: `<verb>_<noun>`, snake_case, no transport prefixes (`api_`, `web_`,
`cli_`) and no context suffixes (`_for_admin`, `_internal`).

Verbs in common use on facades and services:

| Group | Verbs |
| --- | --- |
| Read | `get_`, `list_`, `count_`, `search_`, `is_`, `preview_` |
| Write | `create_`, `add_`, `update_`, `delete_`, `remove_`, `set_`, `clear_` |
| Domain | `scan_`, `sync_`, `generate_`, `apply_`, `rebuild_`, `promote_`, `resolve_`, `validate_` |
| Lifecycle | `start_`, `stop_`, `enable_`, `disable_`, `cancel_` |

Prefer an existing verb. Add a new one only when none of these fits, and use it
consistently.

```python
def get_library(self, library_id: str) -> Library | None: ...
def list_libraries(self) -> list[Library]: ...
def start_scan(self, library: Library, ...) -> StartScanResult: ...
```

Avoid `fetch_`, `api_get_library`, `libraryGet`, `get_library_for_admin`,
`internal_get_library`.

Persistence intent methods (`db.library`, `db.app`, `db.ml`) follow the same
shape and describe an application-level intent, not a SQL operation.

---

## 3. DTOs and domain values

| Where | What | Naming |
| --- | --- | --- |
| `nomarr/helpers/dto/<domain>_dto.py` | Cross-layer request/response shapes | Descriptive CamelCase; common suffixes are `Result`, `Params`, `Item`, `Info`, `Status`, `Config`, `Input`; a few `TypedDict`s end in `Dict` |
| `nomarr/helpers/dataclasses/<name>_dataclass.py` | Frozen domain values persistence returns (`Library`, `SongIdentity`, `WorkerClaim`, ...) | The domain noun, no suffix |
| `nomarr/interfaces/api/types/` | Pydantic request/response models for HTTP | `<Name>Response`, `<Name>Request` |

Rules:

- A DTO used by one service stays in that service's module. Move it to
  `helpers/dto/` when more than one layer uses it.
- Compose types from simpler types instead of redeclaring fields.
- `helpers/` imports nothing from `nomarr`.

---

## 4. Module names

| Layer | Pattern | Example |
| --- | --- | --- |
| Facade | `facades/<domain>.py`, or a package `facades/<domain>/` for large ones | `facades/calibration.py`, `facades/library/` |
| Service | `services/<name>_svc.py`, or a package `services/<name>_svc/` | `services/pipeline_svc.py`, `services/worker_system_svc/` |
| Workflow | `workflows/<domain>/<operation>_wf.py` | `workflows/library/scan_library_full_wf.py` |
| Component | `components/<domain>/<name>_comp.py` | `components/ml/audio/ml_audio_comp.py` |
| Helper | `helpers/<name>.py` or `<name>_helper.py`, no layer suffix | `helpers/task_ids.py`, `helpers/files_helper.py` |
| Persistence | `persistence/api/` (intent facades), `database/<name>_repo.py`, `models/`, `mappers/<name>_mapper.py` | `persistence/database/song_repo.py` |
| Interfaces | `interfaces/api/web/<domain>_if.py`, `interfaces/api/v1/*_if.py`, `interfaces/cli/commands/` | `interfaces/api/web/library_if.py` |

Avoid generic names (`utils.py`, `helpers.py`, `process.py`) and wrong-order
names (`svc_library.py`).

### Composed facades

A large facade is a package whose `__init__.py` exports one composed class built
from mixins in sibling files:

```text
nomarr/facades/library/
├── __init__.py      # LibraryFacade, composed from the mixins
├── admin.py         # LibraryAdminMixin
├── scan.py          # LibraryScanMixin
├── query.py         # LibraryQueryMixin
├── songs.py         # song-level operations
└── config.py        # LibraryFacadeConfig dataclass
```

Only the composed class is the public `<Domain>Facade`; the mixins and config
class are internal. Do not split one class across sibling files without a
package.

---

## 5. Why names carry layer information

- `*Facade` / `*Service` — facade or service layer
- `*_wf` — workflow layer
- `*_comp` — component layer
- `db.library`, `db.app`, `db.ml` — persistence intent facades

A reader can tell from a name which layer a symbol lives in, and a rename is
easy to find by search.

---

## 6. Names within a scope

A name must be unambiguous among the things in its scope. In a function that
only handles tags, `missing` is clear. In one that handles tags and songs, it is
not: say which, `missing_tags` or `missing_songs`. The same goes for `result`,
`data` and similar words: fine when there is only one of them in sight, wrong
when a reader has to guess which one is meant. Fields on shared DTOs are read
far from where they are set, so they always say what they hold.

---

## 7. Variable-name checker

`python scripts/human-scripts/check_naming.py` flags variable-name anti-patterns
(for example `error_msg` instead of `error_message`, `num_workers` instead of
`worker_count`). Its rules live in `scripts/human-scripts/configs/naming_rules.yaml`.

---

## 8. Review checklist

- [ ] Facade and service class names end in `Facade` / `Service`
- [ ] Methods are `<verb>_<noun>` with a verb from the table
- [ ] No transport prefixes or context suffixes
- [ ] Module suffixes match the layer (`_svc`, `_wf`, `_comp`, `_if`, `_repo`)
- [ ] Cross-layer DTOs live in `helpers/dto/`
- [ ] Every name is unambiguous among the things in its scope (section 6)
- [ ] Tunables and policy numbers come from `helpers/constants/` ([architecture](architecture.md#layers))
