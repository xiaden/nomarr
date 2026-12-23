"""Unit tests for the analytics web interface (mechanism-A library scoping).

Verifies that the optional ``library_id`` query parameter is treated as a
URL-encoded natural library name (decoded and resolved via
``get_library_by_name``), that the resolved domain ``Library`` is forwarded to
the analytics service, and that absent/unknown scopes fall back to global
(``library=None``) analytics.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.constants.analytics_limits import TAG_MATRIX_MAX_AXIS_SPECS
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.analytics_if import router as analytics_router
from nomarr.interfaces.api.web.dependencies import get_analytics_service, get_library_service

if TYPE_CHECKING:
    from collections.abc import Iterator


def make_library(*, name: str = "Test Library") -> Library:
    """Build a domain ``Library`` fixture (natural identity)."""
    return Library(
        name=name,
        root_path="D:/Music/Test",
        is_enabled=True,
        watch_mode="off",
        file_write_mode="full",
        library_auto_write=False,
    )


@pytest.fixture
def mock_library_service() -> MagicMock:
    """Provide a mocked library service dependency."""
    return MagicMock()


@pytest.fixture
def mock_analytics_service() -> MagicMock:
    """Provide a mocked analytics service dependency."""
    return MagicMock()


@pytest.fixture
def app(
    mock_library_service: MagicMock,
    mock_analytics_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for analytics endpoints."""
    test_app = FastAPI()
    test_app.include_router(analytics_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service
    test_app.dependency_overrides[get_analytics_service] = lambda: mock_analytics_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.unit
@pytest.mark.mocked
class TestAnalyticsLibraryScoping:
    """Tests for natural-name library scoping of analytics endpoints."""

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_mood_distribution_scopes_to_library_by_name(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_analytics_service: MagicMock,
    ) -> None:
        """A ``library_id`` query param should be decoded and forwarded as the domain Library."""
        library = make_library()
        mock_library_service.get_library_by_name.return_value = library
        mock_analytics_service.get_mood_distribution_with_result.return_value = SimpleNamespace(
            mood_distribution=[SimpleNamespace(mood="happy", count=5, percentage=20.0)]
        )

        response = client.get("/api/web/analytics/mood-distribution", params={"library_id": "Test%20Library"})

        assert response.status_code == 200
        assert response.json() == {"mood_distribution": [{"mood": "happy", "count": 5, "percentage": 20.0}]}
        # Mechanism A: the wire identity is the decoded natural name, never an int PK.
        mock_library_service.get_library_by_name.assert_called_once_with("Test Library")
        assert isinstance(mock_library_service.get_library_by_name.call_args.args[0], str)
        mock_analytics_service.get_mood_distribution_with_result.assert_called_once_with(library=library)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_mood_tier_counts_returns_each_tier_and_scopes_to_library(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_analytics_service: MagicMock,
    ) -> None:
        """The mood chart needs songs per mood in each tier."""
        library = make_library()
        mock_library_service.get_library_by_name.return_value = library
        mock_analytics_service.get_mood_tier_counts_with_result.return_value = SimpleNamespace(
            mood_tier_counts=[SimpleNamespace(mood="happy", strict=1, regular=2, loose=3)]
        )

        response = client.get("/api/web/analytics/mood-tier-counts", params={"library_id": "Test%20Library"})

        assert response.status_code == 200
        assert response.json() == {"mood_tier_counts": [{"mood": "happy", "strict": 1, "regular": 2, "loose": 3}]}
        mock_analytics_service.get_mood_tier_counts_with_result.assert_called_once_with(library=library)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_mood_distribution_global_when_no_library_param(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_analytics_service: MagicMock,
    ) -> None:
        """Omitting ``library_id`` should run global analytics (library=None)."""
        mock_analytics_service.get_mood_distribution_with_result.return_value = SimpleNamespace(mood_distribution=[])

        response = client.get("/api/web/analytics/mood-distribution")

        assert response.status_code == 200
        mock_library_service.get_library_by_name.assert_not_called()
        mock_analytics_service.get_mood_distribution_with_result.assert_called_once_with(library=None)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_mood_distribution_rejects_unknown_library(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_analytics_service: MagicMock,
    ) -> None:
        """See the record this names."""
        mock_library_service.get_library_by_name.return_value = None
        mock_analytics_service.get_mood_distribution_with_result.return_value = SimpleNamespace(mood_distribution=[])

        response = client.get(
            "/api/web/analytics/mood-distribution",
            params={"library_id": "Missing%20Library"},
        )

        assert response.status_code == 404
        mock_library_service.get_library_by_name.assert_called_once_with("Missing Library")
        mock_analytics_service.get_mood_distribution_with_result.assert_not_called()

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_tag_co_occurrences_scopes_to_library(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_analytics_service: MagicMock,
    ) -> None:
        """POST tag-co-occurrences should forward the resolved Library scope."""
        library = make_library()
        mock_library_service.get_library_by_name.return_value = library
        mock_analytics_service.get_tag_co_occurrence.return_value = SimpleNamespace(
            x_tags=[SimpleNamespace(key="genre", value="rock")],
            y_tags=[SimpleNamespace(key="mood", value="happy")],
            matrix=[[1]],
        )

        response = client.post(
            "/api/web/analytics/tag-co-occurrences",
            params={"library_id": "Test%20Library"},
            json={"x": [{"key": "genre", "value": "rock"}], "y": [{"key": "mood", "value": "happy"}]},
        )

        assert response.status_code == 200
        mock_library_service.get_library_by_name.assert_called_once_with("Test Library")
        mock_analytics_service.get_tag_co_occurrence.assert_called_once_with(
            x_tags=[("genre", "rock")],
            y_tags=[("mood", "happy")],
            library=library,
        )

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_collection_overview_scopes_to_library(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_analytics_service: MagicMock,
    ) -> None:
        """GET collection-overview should forward the resolved Library scope."""
        library = make_library()
        mock_library_service.get_library_by_name.return_value = library
        mock_analytics_service.get_collection_overview.return_value = {
            "stats": {
                "file_count": 10,
                "total_duration_ms": 1000,
                "total_file_size_bytes": 100000,
                "avg_track_length_ms": 100.0,
            },
            "year_distribution": [{"year": 2020, "count": 3}],
            "genre_distribution": [{"genre": "Rock", "count": 4}],
        }

        response = client.get(
            "/api/web/analytics/collection-overview",
            params={"library_id": "Test%20Library"},
        )

        assert response.status_code == 200
        mock_library_service.get_library_by_name.assert_called_once_with("Test Library")
        mock_analytics_service.get_collection_overview.assert_called_once_with(library=library)


@pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
def test_every_mood_label_fits_on_one_axis_of_the_tag_matrix(
    client: TestClient,
    mock_analytics_service: MagicMock,
) -> None:
    """Research -> Moods by tag failed with a 422.

    The page asked for 20 of the 22 mood values and the axis cap was 16. The page now
    sends every mood value, so the cap must hold the whole vocabulary the heads produce.
    """
    from nomarr.components.ml.onnx.ml_known_models_comp import KNOWN_MODELS

    moods = sorted({label for labels in KNOWN_MODELS.values() for _, label in labels})
    mock_analytics_service.get_tag_co_occurrence.return_value = SimpleNamespace(
        x_tags=[SimpleNamespace(key="genre", value="Rock")],
        y_tags=[SimpleNamespace(key="nom:mood-regular", value=mood) for mood in moods],
        matrix=[[0] for _ in moods],
    )

    response = client.post(
        "/api/web/analytics/tag-co-occurrences",
        json={"x": [{"key": "genre", "value": "Rock"}], "y": [{"key": "nom:mood-regular", "value": m} for m in moods]},
    )

    assert response.status_code == 200
    assert len(response.json()["y"]) == len(moods)
    # The service must be asked for every mood, not a trimmed prefix.
    assert [value for _, value in mock_analytics_service.get_tag_co_occurrence.call_args.kwargs["y_tags"]] == moods


@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.spec("20261223-194624-a-tag-matrix-request-with-more-tags-on-an-axis-than-the-limit-is-refused")
def test_a_matrix_axis_over_the_limit_is_refused(
    client: TestClient, mock_analytics_service: MagicMock, axis: str
) -> None:
    body = {a: [{"key": "genre", "value": "Rock"}] for a in ("x", "y")}
    body[axis] = [{"key": "genre", "value": f"g{n}"} for n in range(TAG_MATRIX_MAX_AXIS_SPECS + 1)]

    response = client.post("/api/web/analytics/tag-co-occurrences", json=body)

    assert response.status_code == 422
    mock_analytics_service.get_tag_co_occurrence.assert_not_called()
