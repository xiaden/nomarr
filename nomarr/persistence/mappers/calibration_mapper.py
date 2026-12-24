"""Map calibration storage records to domain value objects.

This module is the persistence layer's row↔domain conversion point for
calibration state (ADR-032/040/046): JSONB internals, integer row ids, and generated timestamps never
surface above here.  The two public state converters
(:func:`calibration_state_from_record`,
:func:`calibration_state_from_joined_record`) and the state persistence
payload builder (:func:`calibration_state_payload`) are consumed by
``ml.py``.

Epoch-millisecond handling: ``updated_at`` is integer
milliseconds since epoch (project convention ``now_ms().value``) — never
seconds.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState

if TYPE_CHECKING:
    from nomarr.helpers.dto.calibration_repo_dto import CalibrationStateRecord


def _state_from_data(model_id: str, state_data: dict[str, Any], updated_at: int | None = None) -> CalibrationState:
    """Build a domain state from the JSONB payload and persistence metadata.

    ``sample_count`` round-trips through the ``"n"`` key in the JSONB envelope
    (the repo's internal key for the count).
    """
    return CalibrationState(
        model_id=model_id,
        head_name=str(state_data.get("head_name", "")),
        label=str(state_data.get("label", "")),
        calibration_def_hash=str(state_data.get("calibration_def_hash", "")),
        histogram=state_data.get("histogram", {}),
        histogram_bins=state_data.get("histogram_bins"),
        p5=float(state_data.get("p5", 0.0)),
        p95=float(state_data.get("p95", 1.0)),
        sample_count=int(state_data.get("n", 0)),
        underflow_count=int(state_data.get("underflow_count", 0)),
        overflow_count=int(state_data.get("overflow_count", 0)),
        updated_at=updated_at,
    )


def calibration_state_from_record(record: CalibrationStateRecord) -> CalibrationState:
    """Map a repository row DTO without exposing its row identity."""
    return _state_from_data(record["model_id"], record["state_data"], record["updated_at"])


def calibration_state_from_joined_record(record: dict[str, Any]) -> CalibrationState:
    """Map a repository join result to the same domain contract.

    The joined record carries extra model metadata (including ``backbone_id``)
    for ``RegisteredModel`` construction; the mapper reads only the
    calibration state fields and never forwards ``backbone_id`` (or any model
    metadata) into :class:`CalibrationState` — the domain value has no such
    field.
    """
    return _state_from_data(
        record["model_id"],
        record["state_data"],
        record.get("updated_at"),
    )


def calibration_state_payload(state: CalibrationState) -> dict[str, Any]:
    """Encode domain calibration semantics for the repository JSONB column.

    Produces the exact internal envelope keys the repo/``state_data`` contract
    uses: ``head_name``, ``label``, ``calibration_def_hash``, ``histogram``,
    ``histogram_bins``, ``p5``, ``p95``, ``"n"`` (the repo's internal key for
    ``sample_count``), ``underflow_count``, ``overflow_count``.
    """
    return {
        "head_name": state.head_name,
        "label": state.label,
        "calibration_def_hash": state.calibration_def_hash,
        "histogram": state.histogram,
        "histogram_bins": state.histogram_bins,
        "p5": state.p5,
        "p95": state.p95,
        "n": state.sample_count,
        "underflow_count": state.underflow_count,
        "overflow_count": state.overflow_count,
    }


__all__ = [
    "calibration_state_from_joined_record",
    "calibration_state_from_record",
    "calibration_state_payload",
]
