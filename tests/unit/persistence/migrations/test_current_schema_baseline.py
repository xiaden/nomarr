"""Static checks for the consolidated PostgreSQL schema baseline."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]
_BASELINE_PATH = _REPO_ROOT / "alembic" / "versions" / "001_current_schema_baseline.py"
_VERSIONS_DIR = _REPO_ROOT / "alembic" / "versions"

_EXPECTED_TABLES = {
    "libraries",
    "library_folders",
    "songs",
    "tags",
    "song_mood_calibration_markers",
    "song_tags",
    "song_states",
    "song_state_assignments",
    "pipeline_states",
    "library_scans",
    "ml_models",
    "ml_output_streams",
    "ml_embedding_streams",
    "ml_model_outputs",
    "calibration_states",
    "meta",
    "sessions",
    "worker_health",
    "worker_claims",
    "locks",
    "worker_restart_policies",
    "vram_promises",
    "embeddings",
    "song_duplicate_dismissals",
    "lidarr_notices",
    "lidarr_requests",
    "library_map_layouts",
    "library_map_points",
}


def _baseline_source() -> str:
    return _BASELINE_PATH.read_text(encoding="utf-8")


def _created_tables() -> set[str]:
    tree = ast.parse(_baseline_source())
    tables: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "create_table" or not node.args:
            continue
        table = node.args[0]
        if isinstance(table, ast.Constant) and isinstance(table.value, str):
            tables.add(table.value)
    return tables


@pytest.mark.unit
class TestCurrentSchemaBaseline:
    """Validate that Alembic has one complete, current baseline."""

    @pytest.mark.spec("20261222-023508-a-revision-on-develop-is-never-edited-and-the-revision-chain-has-one-hea")
    @pytest.mark.proves("so the chain always has one head")
    def test_migrations_form_one_linear_chain_from_the_baseline(self) -> None:
        """``alembic upgrade head`` has exactly one path (docs/dev/migrations.md)."""
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        script = ScriptDirectory.from_config(Config(str(_VERSIONS_DIR.parents[1] / "alembic.ini")))
        assert script.get_bases() == ["baseline_20260830"]
        assert len(script.get_heads()) == 1
        chain = list(script.walk_revisions())
        assert all(len(rev._normalized_down_revisions) <= 1 for rev in chain)

    @pytest.mark.spec("20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n")
    @pytest.mark.proves("Every PostgreSQL schema change is an Alembic migration in version control")
    def test_creates_expected_tables_without_historical_navidrome_tables(self) -> None:
        assert _created_tables() == _EXPECTED_TABLES
        source = _baseline_source()
        assert "navidrome_" not in source

    @pytest.mark.spec("20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n")
    @pytest.mark.proves("Every PostgreSQL schema change is an Alembic migration in version control")
    def test_contains_final_schema_constraints(self) -> None:
        source = _baseline_source()
        assert "uq_library_scans_one_in_progress" in source
        assert "uq_ml_embedding_streams_song_backbone" in source
        assert "uq_libraries_name" in source
        assert "uq_libraries_library_uuid" in source
        assert "uq_ml_model_outputs_output_id" in source
        assert "uq_worker_restart_policies_component_id" in source
        assert 'sa.Column("heartbeat_at", sa.BigInteger(), nullable=True)' in source
        assert 'sa.Column("mtime", sa.BigInteger(), nullable=True)' in source
        assert 'sa.Column("file_count", sa.Integer(), nullable=True)' in source
        assert 'sa.Column("last_scanned_at", sa.BigInteger(), nullable=True)' in source


def _tags_create_call():
    """Return the AST ``Call`` node for ``op.create_table("tags", ...)`` in the baseline."""
    tree = ast.parse(_baseline_source())
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "create_table" or not node.args:
            continue
        table = node.args[0]
        if isinstance(table, ast.Constant) and isinstance(table.value, str) and table.value == "tags":
            return node
    return None


def _tags_table_columns() -> list[tuple[str, bool]]:
    """Ordered ``(name, nullable)`` pairs declared on the ``tags`` create_table."""
    call = _tags_create_call()
    assert call is not None, "baseline must create a tags table"
    columns: list[tuple[str, bool]] = []
    for arg in call.args[1:]:
        if not isinstance(arg, ast.Call) or not isinstance(arg.func, ast.Attribute):
            continue
        if arg.func.attr != "Column":
            continue
        name = arg.args[0] if arg.args else None
        if not isinstance(name, ast.Constant) or not isinstance(name.value, str):
            continue
        nullable = True
        for kw in arg.keywords:
            if kw.arg == "nullable":
                nullable = bool(ast.literal_eval(kw.value))
        columns.append((name.value, nullable))
    return columns


def _tags_table_unique_constraints() -> list[tuple[list[str], str | None]]:
    """``(column list, constraint name)`` for each UniqueConstraint on the ``tags`` table."""
    call = _tags_create_call()
    assert call is not None
    uniques: list[tuple[list[str], str | None]] = []
    for arg in call.args[1:]:
        if not isinstance(arg, ast.Call) or not isinstance(arg.func, ast.Attribute):
            continue
        if arg.func.attr == "UniqueConstraint":
            cols = [c.value for c in arg.args if isinstance(c, ast.Constant) and isinstance(c.value, str)]
            name = None
            for kw in arg.keywords:
                if kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    name = kw.value.value
            uniques.append((cols, name))
    return uniques


@pytest.mark.unit
class TestTagSchemaIdentityContract:
    """Canonical migration characterization: the baseline ``tags`` table carries only reusable identity.

    These assertions characterize the canonical ``001_current_schema_baseline``
    migration source: exactly the columns ``id``, ``namespace``, ``name``, ``value``;
    ``namespace`` NOT NULL; uniqueness on the complete ``(namespace, name, value)``
    tuple; and no metadata, FK, or extra index columns. This is source-level
    migration characterization only; it makes no runtime claim.
    """

    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("A tag is exactly namespace, name and value")
    def test_tags_columns_are_exactly_identity_ordered(self) -> None:
        names = [name for name, _ in _tags_table_columns()]
        assert names == ["id", "namespace", "name", "value"]

    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("A tag is exactly namespace, name and value")
    def test_tags_namespace_is_not_null(self) -> None:
        nullability = dict(_tags_table_columns())
        assert nullability["namespace"] is False

    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("so two songs with the same tag share one row")
    def test_tags_unique_constraint_covers_complete_identity(self) -> None:
        named = [(cols, n) for cols, n in _tags_table_unique_constraints() if n == "uq_tags_name_value_ns"]
        assert named, "tags must declare the canonical uq_tags_name_value_ns unique constraint"
        cols, _ = named[0]
        assert cols == ["namespace", "name", "value"]
