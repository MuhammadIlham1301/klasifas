"""Test adopsi revision Alembic legacy 0003 (kompatibilitas migration).

Seluruh test memakai TEST_DATABASE_URL. Test unit memakai tabel sementara
berawalan ``adhoc_`` agar tidak mengubah skema aplikasi/development/production.
Test integrasi upgrade dijalankan di file terpisah agar tidak mengunci transaksi.
"""
import types

import pytest
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db
from app.services import legacy_revision
from app.services.legacy_revision import (
    ADOPTED,
    CANONICAL_REVISION,
    LEGACY_REVISION,
    NOOP,
    LegacyAdoptError,
    adopt_legacy_0003,
)

TMP_VERSION = "adhoc_alembic_version"
TMP_TICKETS = "adhoc_tickets"

PHOTO_SIZE_SQL = "photo_size_bytes IS NULL OR (photo_size_bytes BETWEEN 1 AND 3145728)"
PHOTO_MIME_SQL = "photo_mime_type IS NULL OR photo_mime_type IN ('image/jpeg', 'image/png')"


@pytest.fixture()
def app():
    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with test_app.app_context():
        yield test_app


def _photo_constraints_on(connection):
    inspector = inspect(connection)
    if not inspector.has_table(TMP_TICKETS):
        return False
    names = {c.get("name") for c in inspector.get_check_constraints(TMP_TICKETS)}
    return {"ck_tickets_photo_size_bytes", "ck_tickets_photo_mime_type"} <= names


def _drop_tmp(conn):
    conn.execute(text(f"DROP TABLE IF EXISTS {TMP_TICKETS}"))
    conn.execute(text(f"DROP TABLE IF EXISTS {TMP_VERSION}"))
    conn.commit()


def _setup(conn, *, heads, with_constraints=True):
    conn.execute(text(f"CREATE TABLE {TMP_VERSION} (version_num varchar(255) NOT NULL)"))
    for rev in heads:
        conn.execute(
            text(f"INSERT INTO {TMP_VERSION} (version_num) VALUES (:r)"), {"r": rev}
        )
    conn.execute(
        text(
            f"CREATE TABLE {TMP_TICKETS} ("
            "id integer, photo_size_bytes integer, photo_mime_type varchar(100))"
        )
    )
    if with_constraints:
        conn.execute(
            text(
                f"ALTER TABLE {TMP_TICKETS} ADD CONSTRAINT "
                f"ck_tickets_photo_size_bytes CHECK ({PHOTO_SIZE_SQL})"
            )
        )
        conn.execute(
            text(
                f"ALTER TABLE {TMP_TICKETS} ADD CONSTRAINT "
                f"ck_tickets_photo_mime_type CHECK ({PHOTO_MIME_SQL})"
            )
        )
    conn.commit()


def _heads(conn):
    rows = conn.execute(text(f"SELECT version_num FROM {TMP_VERSION}")).scalars().all()
    conn.commit()
    return tuple(rows)


@pytest.fixture()
def panel(app, monkeypatch):
    conn = db.engine.connect()
    _drop_tmp(conn)
    monkeypatch.setattr(
        legacy_revision,
        "MigrationContext",
        types.SimpleNamespace(
            configure=lambda connection, opts=None: MigrationContext.configure(
                connection, opts={"version_table": TMP_VERSION}
            )
        ),
    )
    monkeypatch.setattr(legacy_revision, "_has_photo_constraints", _photo_constraints_on)
    monkeypatch.setattr(legacy_revision, "VERSION_TABLE", TMP_VERSION)
    yield conn
    _drop_tmp(conn)
    conn.close()


def test_legacy_revision_is_adopted(panel):
    _setup(panel, heads=[LEGACY_REVISION])
    assert adopt_legacy_0003(panel) == ADOPTED
    panel.commit()
    assert _heads(panel) == (CANONICAL_REVISION,)


def test_other_valid_revisions_are_noop(panel):
    for rev in (CANONICAL_REVISION, "0003_ticket_photo_bridge", "0004_hybrid_chatbot"):
        _drop_tmp(panel)
        _setup(panel, heads=[rev])
        assert adopt_legacy_0003(panel) == NOOP
        panel.commit()
        assert _heads(panel) == (rev,)


def test_missing_photo_constraints_blocks_adoption(panel):
    _setup(panel, heads=[LEGACY_REVISION], with_constraints=False)
    with pytest.raises(LegacyAdoptError):
        adopt_legacy_0003(panel)
    panel.rollback()
    assert _heads(panel) == (LEGACY_REVISION,)


def test_multi_row_version_is_rejected(panel):
    _setup(panel, heads=[LEGACY_REVISION, "0004_hybrid_chatbot"])
    with pytest.raises(LegacyAdoptError):
        adopt_legacy_0003(panel)
    panel.rollback()
    assert set(_heads(panel)) == {LEGACY_REVISION, "0004_hybrid_chatbot"}


def test_adoption_is_idempotent(panel):
    _setup(panel, heads=[LEGACY_REVISION])
    assert adopt_legacy_0003(panel) == ADOPTED
    panel.commit()
    assert adopt_legacy_0003(panel) == NOOP
    panel.commit()
    assert _heads(panel) == (CANONICAL_REVISION,)
