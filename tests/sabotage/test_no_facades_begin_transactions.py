"""Sabotage tests: transaction policy and facade API shape (AR-1, AR-2).

Shipped state (AR-2 / AR-SDR-4):
- WRITE facade methods succeed WITHOUT a ``transaction()`` context; the
  ``transaction()`` context manager and the ``_require_transaction`` guard
  have been removed from all facades (``LibraryDb``, ``AppDb``, ``MlDb`` and
  their sub-facades). Callers may invoke write methods directly.
- READ facade methods use SQLAlchemy autobegin (no explicit transaction).
- ``FacadeMisuseError`` is no longer part of the shipped API and must not be
  importable from ``nomarr.helpers.exceptions``.
- Facade methods return domain objects (TypedDict-like) with typed fields and
  accept domain-shaped payloads (not integer PKs).
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library

# ---------------------------------------------------------------------------
# Test 3: Facades expose no transaction() or _require_transaction
# ---------------------------------------------------------------------------


class TestNoTransactionContract:
    """Shipped state: transaction() and _require_transaction are removed.

    Per AR-SDR-4, ``transaction()`` and ``_require_transaction``
    have been removed from every facade. Facades must not expose them.
    """

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    @pytest.mark.requires_database
    def test_facades_do_not_expose_transaction(self, db):
        """LibraryDb, AppDb, and MlDb must not expose a transaction() method."""
        for facade in (db.library, db.app, db.ml):
            assert not hasattr(facade, "transaction"), f"{type(facade).__name__} must not have a transaction() method"
            assert not hasattr(facade, "_require_transaction"), (
                f"{type(facade).__name__} must not have a _require_transaction guard"
            )

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    @pytest.mark.requires_database
    def test_sub_facades_do_not_expose_transaction(self, db):
        """Sub-facades (songs, tags, scans, regions) must not expose transaction()."""
        for sub in (db.library.songs, db.library.tags, db.library.scans, db.library.regions):
            assert not hasattr(sub, "transaction"), f"{type(sub).__name__} must not have a transaction() method"


# ---------------------------------------------------------------------------
# Test 4: Read methods work without explicit transaction
# ---------------------------------------------------------------------------


class TestReadMethodsWorkWithoutTransaction:
    """Shipped state: read methods work without an explicit transaction.

    Per AR-2, READ methods use SQLAlchemy autobegin safely. They do NOT have
    the guard clause and do NOT require ``transaction()``.
    """

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Components, services and workflows talk to persistence only in shared domain entities")
    @pytest.mark.requires_database
    def test_read_method_works_without_explicit_transaction(self, db, seed_data):
        """Calling a READ facade method without transaction() succeeds."""
        # list_libraries is a READ method — should work without transaction
        result = db.library.list_libraries()
        assert result, "seeded libraries must be listed without requiring transaction()"
        assert all(isinstance(item, Library) for item in result), "reads return domain entities, not rows"

        # get_library is also a READ method
        library = seed_data["libraries"][0]
        lib = db.library.get_library(library)
        assert lib is not None, "get_library should return a result for a valid library ID"
        assert lib.library_uuid == library.library_uuid


# ---------------------------------------------------------------------------
# Test 6: Facade methods accept domain identifiers
# ---------------------------------------------------------------------------


class TestFacadeMethodsAcceptDomainIdentifiers:
    """Check that facade methods accept domain-shaped payloads.

    Target behavior: add_library accepts a dict with 'name', 'path', etc.
    (domain identifiers), not an integer PK.

    This test verifies the public API shape — callers pass domain payloads,
    not database-specific identifiers.
    """

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Components, services and workflows talk to persistence only in shared domain entities")
    @pytest.mark.requires_database
    def test_facade_methods_accept_domain_identifiers(self, db, seed_data):
        """Facade methods accept domain-shaped payloads.

        Checks that add_library accepts a dict with 'name', 'path', 'library_type'.
        This verifies the API contract — callers pass domain payloads.
        """
        library = Library(name="DomainShapeTestLib", root_path="/tmp/domain_shape_test")
        result = db.library.create_library(library)
        assert isinstance(result, Library)
        assert result.name == library.name
        assert result.root_path == library.root_path
        assert db.library.get_library(result) is not None
        db.library.remove_library(result)
