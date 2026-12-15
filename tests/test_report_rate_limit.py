"""Pengujian rate limiting POST /lapor (10 permintaan/menit per IP klien)."""
import re

import pytest
from flask import g
from sqlalchemy import delete, select, update

from app.extensions import db
from app.models.category import Category
from app.models.ticket import Ticket
from app.services.ticket_report import BUILDING_NAME

CSRF_TOKEN_PATTERN = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture()
def app():
    from app import create_app

    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=True)

    with test_app.app_context():
        baseline_ticket_ids = set(db.session.scalars(select(Ticket.id)).all())
        baseline_categories = {
            category.code: category.is_active
            for category in db.session.scalars(select(Category)).all()
        }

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

            with db.engine.begin() as cleanup_connection:
                if baseline_ticket_ids:
                    cleanup_connection.execute(
                        delete(Ticket).where(
                            Ticket.id.notin_(baseline_ticket_ids)
                        )
                    )
                else:
                    cleanup_connection.execute(delete(Ticket))

                for code, is_active in baseline_categories.items():
                    cleanup_connection.execute(
                        update(Category)
                        .where(Category.code == code)
                        .values(is_active=is_active)
                    )

            db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


def _get_csrf_token(client):
    g.pop("csrf_token", None)
    response = client.get("/lapor")
    assert response.status_code == 200
    match = CSRF_TOKEN_PATTERN.search(response.get_data(as_text=True))
    assert match is not None
    return match.group(1)


def _valid_data():
    return {
        "description": "Lampu ruang kelas mati sejak pagi.",
        "building_name": BUILDING_NAME,
        "floor_number": "1",
        "room_name": "Ruang 1.1",
        "location_detail": "Dekat pintu masuk",
        "reporter_category_id": "",
        "reporter_name": "",
        "reporter_contact": "",
    }


def test_report_rate_limit_allows_ten_then_rejects(client):
    token = _get_csrf_token(client)
    payload = dict(_valid_data())
    payload["csrf_token"] = token

    for _ in range(10):
        response = client.post("/lapor", data=payload)
        assert response.status_code == 200

    rejected = client.post("/lapor", data=payload)
    assert rejected.status_code == 429
    assert "Batas frekuensi pengiriman laporan tercapai" in rejected.get_data(
        as_text=True
    )
    assert int(rejected.headers["Retry-After"]) > 0


def test_report_rate_limit_counts_invalid_submissions(client):
    token = _get_csrf_token(client)
    invalid_payload = {"csrf_token": token, "description": ""}

    for _ in range(10):
        response = client.post("/lapor", data=invalid_payload)
        assert response.status_code == 400

    rejected = client.post("/lapor", data=invalid_payload)
    assert rejected.status_code == 429
    assert int(rejected.headers["Retry-After"]) > 0


def test_report_normal_flow_unaffected_within_limit(client):
    token = _get_csrf_token(client)
    payload = dict(_valid_data())
    payload["csrf_token"] = token

    response = client.post("/lapor", data=payload)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    ticket = db.session.scalar(select(Ticket).order_by(Ticket.id.desc()))
    assert ticket is not None
