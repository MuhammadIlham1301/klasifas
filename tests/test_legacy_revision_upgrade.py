"""Test integrasi: adopsi revision + upgrade chain 0003 -> head.

Memakai TEST_DATABASE_URL sebagai basis server pengujian. Test membuat database
sementara terpisah (klasifas_adopt_test_<suffix>) pada server tersebut, menjalankan
migrasi di sana lewat app Flask sementara, lalu menghapusnya. Database pengujian
aplikasi tidak diubah.
"""
import re

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app import create_app
from app.extensions import db
from app.services.legacy_revision import ADOPTED, VERSION_TABLE, adopt_legacy_0003


@pytest.fixture()
def app():
    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with test_app.app_context():
        yield test_app


def _config():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    cfg = Config(str(root / "migrations" / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    return cfg


def test_upgrade_reaches_head_from_canonical(app):
    base_url = db.engine.url
    if not (base_url.database or "").endswith("_test_db"):
        pytest.skip("Hanya untuk database pengujian (_test_db).")

    suffix = re.sub(r"\W", "", base_url.database)[-6:]
    scratch = f"klasifas_adopt_test_{suffix}"
    admin = create_engine(base_url.set(database="postgres"), isolation_level="AUTOCOMMIT")

    scratch_app = None
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{scratch}"'))
            conn.execute(text(f'CREATE DATABASE "{scratch}"'))

        # App sementara terikat ke scratch DB; env.py memakai engine app ini.
        scratch_app = create_app("testing")
        scratch_app.config["SQLALCHEMY_DATABASE_URI"] = base_url.set(
            database=scratch
        ).render_as_string(hide_password=False)
        with scratch_app.app_context():
            command.upgrade(_config(), "0003_ticket_photo_constraints")
            assert adopt_legacy_0003(db.session.connection()) != ADOPTED
            command.upgrade(_config(), "head")

            final = (
                db.session.execute(text(f"SELECT version_num FROM {VERSION_TABLE}"))
                .scalars()
                .all()
            )
            assert final == ["0005_user_profile"]
            assert inspect(db.session.connection()).has_table("tickets")
            db.session.remove()
    finally:
        if scratch_app is not None:
            with scratch_app.app_context():
                db.session.remove()
                db.engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{scratch}"'))
        admin.dispose()
