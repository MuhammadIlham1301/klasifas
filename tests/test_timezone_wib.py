"""BUG-01: presentasi timestamp harus menampilkan WIB, bukan UTC berlabel WIB."""
import hashlib
import secrets
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, select
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.ticket import Ticket
from app.models.user import User
from app.services.audit_service import log_status_change
from app.utils.filters import WIB, to_wib

UTC_DT = datetime(2026, 1, 1, 7, 0, tzinfo=timezone.utc)


# --- Filter unit ---
def test_to_wib_converts_utc_to_wib():
    result = to_wib(UTC_DT)
    assert result.tzinfo is WIB
    assert result.strftime("%Y-%m-%d %H:%M") == "2026-01-01 14:00"


def test_to_wib_treats_naive_as_utc():
    result = to_wib(datetime(2026, 1, 1, 7, 0))
    assert result.tzinfo is WIB
    assert result.strftime("%H:%M") == "14:00"


def test_to_wib_none_returns_none():
    assert to_wib(None) is None


# --- Render halaman audit log ---
@pytest.fixture()
def app():
    from app import create_app

    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    with test_app.app_context():
        connection = db.engine.connect()
        transaction = connection.begin()
        db.session.remove()
        db.session.configure(
            bind=connection, join_transaction_mode="create_savepoint"
        )
        try:
            yield test_app
        finally:
            db.session.remove()
            if transaction.is_active:
                transaction.rollback()
            connection.close()
            db.session.configure(bind=None)
            db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


def _login_admin(client) -> User:
    user = User(
        username=f"admin_{secrets.token_hex(4)}",
        full_name="Admin Uji",
        password_hash=generate_password_hash("Valid-Test-Pass-123!"),
        role="admin_sarpras",
        is_active=True,
    )
    db.session.add(user)
    db.session.flush()
    with client.session_transaction() as sess:
        sess["user_id"] = user.id
        sess["role"] = user.role
        sess.permanent = True
    return user


def test_audit_log_page_displays_wib(client, app):
    admin = _login_admin(client)
    ticket = Ticket(
        ticket_code="KF-ABC234",
        access_token_hash=hashlib.sha256(secrets.token_hex(8).encode()).hexdigest(),
        description="Keluhan uji timezone",
        status="Baru",
        building_name="Gedung FTII",
        floor_number=2,
        room_name="Lab 2.1",
        created_at=UTC_DT,
        updated_at=UTC_DT,
    )
    db.session.add(ticket)
    db.session.flush()

    entry = log_status_change(
        ticket_id=ticket.id,
        actor_user_id=admin.id,
        actor_role="admin_sarpras",
        old_status="Baru",
        new_status="Terverifikasi",
        note="uji wib",
    )
    entry.created_at = UTC_DT
    db.session.flush()

    resp = client.get("/admin/audit-log")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "14:00 WIB" in body
    assert "07:00 WIB" not in body
