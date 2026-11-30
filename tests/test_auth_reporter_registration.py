"""Integration tests: registrasi dan login Pelapor FR-14."""
import logging
import secrets

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models.user import User
from app.routes.auth import (
    login_account_limiter,
    login_ip_limiter,
    register_ip_limiter,
    register_username_limiter,
)
from app.utils.password import verify_password

PASSWORD = "Valid-Pelapor-Pass-123!"
SUFFIX = secrets.token_hex(3)


def _nim():
    return str(secrets.randbelow(9_000_000_000) + 1_000_000_000)


def _email(name="pelapor"):
    return f"{name}_{SUFFIX}_{secrets.token_hex(4)}@example.com"


def _username(name):
    return f"{name}_{SUFFIX}"


@pytest.fixture()
def app():
    for limiter in (
        login_account_limiter,
        login_ip_limiter,
        register_ip_limiter,
        register_username_limiter,
    ):
        limiter.reset()

    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    with test_app.app_context():
        baseline_user_ids = set(db.session.scalars(select(User.id)).all())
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
            transaction.rollback()
            connection.close()
            db.session.configure(bind=None)
            with db.engine.begin() as cleanup_connection:
                if baseline_user_ids:
                    cleanup_connection.execute(
                        delete(User).where(User.id.notin_(baseline_user_ids))
                    )
                else:
                    cleanup_connection.execute(delete(User))
            db.engine.dispose()
            for limiter in (
                login_account_limiter,
                login_ip_limiter,
                register_ip_limiter,
                register_username_limiter,
            ):
                limiter.reset()


@pytest.fixture()
def client(app):
    return app.test_client()


def _create_user(username, role="reporter", nim=None, email=None):
    user = User(
        username=username,
        full_name=f"Pengguna {username}",
        nim=nim,
        email=email,
        role=role,
        password_hash=generate_password_hash(PASSWORD, method="scrypt"),
        is_active=True,
    )
    db.session.add(user)
    db.session.flush()
    return user


def _register(
    client,
    *,
    nim=None,
    full_name="Pelapor Baru",
    email=None,
    program_study="STI",
    class_year="2024",
    password=PASSWORD,
):
    return client.post(
        "/auth/pelapor/daftar",
        data={
            "full_name": full_name,
            "nim": nim or _nim(),
            "program_study": program_study,
            "class_year": class_year,
            "email": email or _email(),
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=False,
    )


def _login(client, identifier, password=PASSWORD):
    return client.post(
        "/auth/pelapor/login",
        data={"username": identifier, "password": password},
        follow_redirects=False,
    )


def test_registration_form_renders_profile_fields_and_csrf(client):
    response = client.get("/auth/pelapor/daftar")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'action="/auth/pelapor/daftar"' in body
    for field in (
        "full_name",
        "nim",
        "program_study",
        "class_year",
        "email",
        "password",
        "confirm_password",
        "csrf_token",
    ):
        assert f'name="{field}"' in body
    assert 'name="username"' not in body


def test_registration_creates_active_reporter_with_internal_username(client):
    nim = _nim()
    email = _email("profile")
    response = _register(client, nim=nim, email=email.upper())

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/pelapor/login")

    user = db.session.scalar(select(User).where(User.nim == nim))
    assert user is not None
    assert user.role == "reporter"
    assert user.is_active is True
    assert user.nim == nim
    assert user.program_study == "STI"
    assert user.class_year == 2024
    assert user.email == email
    assert user.username != user.nim
    assert user.username.startswith("reporter_")
    assert verify_password(user.password_hash, PASSWORD)

    with client.session_transaction() as session_data:
        assert "reporter_id" not in session_data
        assert "user_id" not in session_data


def test_registered_reporter_logs_in_with_nim_and_profile_shows_it(client):
    nim = _nim()
    assert _register(client, nim=nim, full_name="Pelapor Profil").status_code == 302

    assert _login(client, nim).status_code == 302
    with client.session_transaction() as session_data:
        assert "reporter_id" in session_data

    profile = client.get("/auth/pelapor/login").get_data(as_text=True)
    assert "Pelapor Profil" in profile
    assert f"NIM: {nim}" in profile


def test_legacy_reporter_logs_in_with_username(client):
    reporter = _create_user(_username("legacy_reporter"))

    assert _login(client, reporter.username).status_code == 302
    with client.session_transaction() as session_data:
        assert session_data["reporter_id"] == reporter.id


def test_registration_rejects_duplicate_nim_and_email_case_insensitive(client):
    nim = _nim()
    email = _email("duplicate")
    assert _register(client, nim=nim, email=email).status_code == 302

    duplicate_nim = _register(client, nim=nim, email=_email("other"))
    assert duplicate_nim.status_code == 400
    assert "NIM sudah dipakai." in duplicate_nim.get_data(as_text=True)

    duplicate_email = _register(
        client,
        nim=_nim(),
        email=email.upper(),
    )
    assert duplicate_email.status_code == 400
    assert "Email sudah dipakai." in duplicate_email.get_data(as_text=True)


def test_registration_prevents_nim_collision_with_staff_username(client):
    nim = _nim()
    _create_user(nim, role="admin_sarpras")

    response = _register(client, nim=nim)

    assert response.status_code == 400
    assert "NIM sudah dipakai." in response.get_data(as_text=True)


def test_registration_prevents_nim_collision_with_legacy_username(client):
    nim = _nim()
    _create_user(nim, role="reporter")

    response = _register(client, nim=nim)

    assert response.status_code == 400
    assert "NIM sudah dipakai." in response.get_data(as_text=True)


def test_registration_ignores_injected_role_and_status(client):
    nim = _nim()
    response = client.post(
        "/auth/pelapor/daftar",
        data={
            "full_name": "Pelapor Aman",
            "nim": nim,
            "program_study": "TI",
            "class_year": "2023",
            "email": _email("role_guard"),
            "password": PASSWORD,
            "confirm_password": PASSWORD,
            "role": "admin_sarpras",
            "is_active": "false",
        },
    )

    assert response.status_code == 302
    user = db.session.scalar(select(User).where(User.nim == nim))
    assert user.role == "reporter"
    assert user.is_active is True


@pytest.mark.parametrize(
    "payload,field",
    [
        ({"full_name": ""}, "full_name"),
        ({"nim": "123"}, "nim"),
        ({"nim": "123456789a"}, "nim"),
        ({"program_study": "XX"}, "program_study"),
        ({"class_year": "1999"}, "class_year"),
        ({"class_year": "2027"}, "class_year"),
        ({"email": "bukan-email"}, "email"),
        ({"password": "pendek"}, "password"),
        ({"password": "A" * 129}, "password"),
        ({"password": "beda", "confirm_password": "Beda-Password-123!"}, "confirm_password"),
    ],
)
def test_registration_validation_errors(client, payload, field):
    nim = _nim()
    data = {
        "full_name": "Pelapor Valid",
        "nim": nim,
        "program_study": "STI",
        "class_year": "2024",
        "email": _email("valid"),
        "password": PASSWORD,
        "confirm_password": PASSWORD,
    }
    data.update(payload)

    response = client.post("/auth/pelapor/daftar", data=data)

    assert response.status_code == 400
    assert field in response.get_data(as_text=True)
    assert db.session.scalar(select(User).where(User.nim == nim)) is None


def test_registration_integrity_error_is_generic_and_does_not_leak(client, monkeypatch, caplog):
    nim = _nim()

    def raise_integrity_error():
        raise IntegrityError("insert", {}, Exception("duplicate"))

    monkeypatch.setattr(db.session, "commit", raise_integrity_error)

    with caplog.at_level(logging.ERROR, logger="app.routes.auth"):
        response = _register(client, nim=nim)

    assert response.status_code == 400
    assert "Registrasi tidak dapat diproses" in response.get_data(as_text=True)
    assert "Registration integrity failure" in caplog.text
    assert PASSWORD not in caplog.text
    assert nim not in caplog.text
    assert "scrypt" not in caplog.text


def test_registration_nim_rate_limit_is_three_per_hour(client):
    nim = _nim()
    assert _register(client, nim=nim).status_code == 302
    assert _register(client, nim=nim).status_code == 400
    assert _register(client, nim=nim).status_code == 400

    blocked = _register(client, nim=nim)

    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"]


def test_registration_ip_rate_limit_is_ten_per_hour(client):
    for _ in range(10):
        assert _register(client, nim=_nim()).status_code == 302

    blocked = _register(client, nim=_nim())

    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"]


def test_registration_requires_csrf(client, app):
    app.config["WTF_CSRF_ENABLED"] = True

    response = client.post(
        "/auth/pelapor/daftar",
        data={
            "full_name": "Pelapor CSRF",
            "nim": _nim(),
            "program_study": "STI",
            "class_year": "2024",
            "email": _email("csrf"),
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        },
    )

    assert response.status_code == 400
    assert "Token keamanan" in response.get_data(as_text=True)


def test_registration_escapes_full_name_input(client):
    nim = _nim()
    _create_user(nim, role="admin_sarpras")

    response = _register(
        client,
        nim=nim,
        full_name="<script>alert(1)</script>",
    )
    body = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body


def test_staff_session_is_redirected_away_from_registration(client):
    staff = _create_user(_username("staf_register"), role="teknisi")
    assert client.post(
        "/auth/login",
        data={"username": staff.username, "password": PASSWORD},
    ).status_code == 302

    response = client.get("/auth/pelapor/daftar")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login")
