"""CalibrationRepo — CRUD for ``calibration_states``.

Uses shared persistence primitives for simple lookups and direct SQLAlchemy Core for
upserts and joins.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, delete, select, update

from nomarr.helpers.dto.calibration_repo_dto import (
    CalibrationStateJoined,
    CalibrationStateRecord,
)
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.calibration_state import CalibrationState
from nomarr.persistence.models.ml_model import MlModel
from nomarr.persistence.sql.exceptions import map_persistence_exceptions
from nomarr.persistence.sql.primitives import insert_one

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, scoped_session

_T_STATE = cast("Table", CalibrationState.__table__)


def _state_identity_clauses(model_id: str, head_name: str, label: str) -> list[Any]:
    """Return the JSONB head/label predicates identifying one calibration state.

    ``head_name``/``label`` live inside the ``state_data`` JSONB envelope
    (there are no dedicated columns), so every state predicate filters on the
    stable ``model_id`` plus JSONB ``head_name`` and ``label``.  ``.astext``
    predicates compile to the PostgreSQL ``->>`` operator.
    """
    return [
        _T_STATE.c.model_id == model_id,
        _T_STATE.c.state_data["head_name"].astext == head_name,
        _T_STATE.c.state_data["label"].astext == label,
    ]


def _row_to_state_record(row: Row[*tuple[Any, ...]]) -> CalibrationStateRecord:
    """Convert a SQLAlchemy ``Row`` to a ``CalibrationStateRecord`` TypedDict."""
    m = row._mapping
    return CalibrationStateRecord(
        id=m["id"],
        model_id=m["model_id"],
        state_data=m["state_data"],
        updated_at=m["updated_at"],
    )


def _row_to_state_joined(row: Row[*tuple[Any, ...]]) -> CalibrationStateJoined:
    """Convert a SQLAlchemy join ``Row`` to a ``CalibrationStateJoined``."""
    m = row._mapping
    return CalibrationStateJoined(
        model_id=m["model_id"],
        state_data=m["state_data"],
        updated_at=m["updated_at"],
        id=m["id"],
        path=m["path"],
        model_type=m["model_type"],
        backbone_id=m["backbone_id"],
        backbone=m["backbone"],
        head_type=m["head_type"],
        model_stem=m["model_stem"],
        output_count=m["output_count"],
        fully_configured=m["fully_configured"],
        is_known=m["is_known"],
        source=m["source"],
        head_release_date=m["head_release_date"],
        embedder_release_date=m["embedder_release_date"],
    )


class CalibrationRepo:
    """Repository for the ``calibration_states`` table."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    # ── calibration state ───────────────────────────────────────

    def set_state(self, model_id: str, state_data: dict[str, Any]) -> CalibrationStateRecord:
        """Upsert a calibration state for a model/head/label.

        The public signature keeps ``(model_id, state_data)`` (``ml.py`` calls
        it), but the upsert predicates use the complete
        ``(model_id, head_name, label)`` logical identity.  ``head_name`` and
        ``label`` are read from the JSONB payload only to form that identity;
        the row is always located by the JSONB predicates via
        :func:`_state_identity_clauses`, never by a storage primary key.
        """
        with map_persistence_exceptions(self._session):
            now = now_ms().value
            head_name = str(state_data.get("head_name", ""))
            label = str(state_data.get("label", ""))
            existing = self.get_state_by_identity(model_id, head_name, label)
            if existing is not None:
                with self._session.begin_nested():
                    stmt = (
                        update(_T_STATE)
                        .where(*_state_identity_clauses(model_id, head_name, label))
                        .values(state_data=state_data, updated_at=now)
                        .returning(_T_STATE)
                    )
                    result = self._session.execute(stmt)
                    row = result.fetchone()
                self._session.commit()
                assert row is not None
                return _row_to_state_record(row)

            with self._session.begin_nested():
                row = insert_one(
                    _T_STATE,
                    {
                        "model_id": model_id,
                        "state_data": state_data,
                        "updated_at": now,
                    },
                    session=self._session,
                )
            self._session.commit()
            return _row_to_state_record(row)

    def get_state_by_identity(self, model_id: str, head_name: str, label: str) -> CalibrationStateRecord | None:
        """Fetch one state by owning model and logical head/label identity."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T_STATE).where(*_state_identity_clauses(model_id, head_name, label))
            result = self._session.execute(stmt)
            row = result.fetchone()
            return _row_to_state_record(row) if row else None

    def list_states(self) -> list[CalibrationStateRecord]:
        """Return all calibration state rows."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T_STATE)
            result = self._session.execute(stmt)
            return [_row_to_state_record(r) for r in result.all()]

    def list_states_with_models(self) -> list[CalibrationStateJoined]:
        """Return calibration states joined with model metadata.

        Each result is a typed, repository-internal ``CalibrationStateJoined``
        carrying the state fields (``model_id``/``state_data``/``updated_at``)
        plus the model metadata needed to build a ``RegisteredModel``.  Integer
        row ids and the JSONB envelope are never exposed to callers.
        """
        with map_persistence_exceptions(self._session):
            cs = _T_STATE
            mm = MlModel.__table__
            stmt = select(
                cs.c.model_id,
                cs.c.state_data,
                cs.c.updated_at,
                mm.c.id,
                mm.c.path,
                mm.c.model_type,
                mm.c.backbone_id,
                mm.c.backbone,
                mm.c.head_type,
                mm.c.model_stem,
                mm.c.output_count,
                mm.c.fully_configured,
                mm.c.is_known,
                mm.c.source,
                mm.c.head_release_date,
                mm.c.embedder_release_date,
            ).select_from(cs.join(mm, cs.c.model_id == mm.c.id))
            result = self._session.execute(stmt)
            return [_row_to_state_joined(r) for r in result.all()]

    def truncate_states(self) -> None:
        """Delete all rows from ``calibration_states`` (full reset)."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(_T_STATE))
            self._session.commit()
