"""Pengujian kontrak endpoint dan widget Hybrid AI Chatbot (tanpa panggilan jaringan nyata)."""
import io
import json
import urllib.error

import pytest
from sqlalchemy import delete, select
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.chat_log import ChatLog
from app.models.faq import FAQ
from app.models.user import User
from app.routes.chatbot import chatbot_daily_limiter, chatbot_limiter
from app.services import chatbot_service as service

TEST_ONLY_TICKET_TOKEN = "TestOnlyTicketToken123"
TEST_ONLY_GEMINI_API_KEY = "AIzaTestOnly000000000000000000000000"
TEST_ONLY_GEMINI_CONFIG_KEY = "test-only-gemini-config-key"
TEST_ONLY_PASSWORD = "Test-Only-Pass-123!"
PASSWORD_HASH = generate_password_hash(TEST_ONLY_PASSWORD, method="scrypt")


@pytest.fixture()
def app():
    from app import create_app

    chatbot_limiter.reset()
    chatbot_daily_limiter.reset()
    test_app = create_app("testing")
    test_app.config.update(GEMINI_API_KEY=TEST_ONLY_GEMINI_CONFIG_KEY)

    with test_app.app_context():
        baseline_faq_ids = set(db.session.scalars(select(FAQ.id)).all())
        baseline_log_ids = set(db.session.scalars(select(ChatLog.id)).all())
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
            if transaction.is_active:
                transaction.rollback()
            connection.close()
            db.session.configure(bind=None)

            with db.engine.begin() as cleanup_conn:
                if baseline_log_ids:
                    cleanup_conn.execute(
                        delete(ChatLog).where(ChatLog.id.notin_(baseline_log_ids))
                    )
                else:
                    cleanup_conn.execute(delete(ChatLog))

                if baseline_faq_ids:
                    cleanup_conn.execute(
                        delete(FAQ).where(FAQ.id.notin_(baseline_faq_ids))
                    )
                else:
                    cleanup_conn.execute(delete(FAQ))

                if baseline_user_ids:
                    cleanup_conn.execute(
                        delete(User).where(User.id.notin_(baseline_user_ids))
                    )
                else:
                    cleanup_conn.execute(delete(User))

            db.engine.dispose()

    chatbot_limiter.reset()
    chatbot_daily_limiter.reset()


def _fake_gemini(monkeypatch, body=None, error=None, errors=None):
    calls = []
    error_seq = list(errors) if errors is not None else None

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        if error_seq is not None:
            if error_seq:
                next_err = error_seq.pop(0)
                if next_err is not None:
                    raise next_err
        elif error:
            raise error
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(service.urllib.request, "urlopen", fake_urlopen)
    return calls


OK_BODY = {"candidates": [{"content": {"parts": [{"text": "Halo!"}]}}]}


def _post(app, payload):
    return app.test_client().post("/chatbot/pesan", json=payload)


def test_reply_and_key_stays_server_side(app, monkeypatch):
    calls = _fake_gemini(monkeypatch, OK_BODY)
    response = _post(app, {"message": "pertanyaan bebas tanpa faq"})

    data = response.get_json()
    assert response.status_code == 200
    assert data["reply"] == "Halo!"
    assert data["source"] == "ai"
    req, timeout = calls[0]
    assert TEST_ONLY_GEMINI_CONFIG_KEY not in req.full_url
    assert req.get_header("X-goog-api-key") == TEST_ONLY_GEMINI_CONFIG_KEY
    assert timeout == 12
    sent_payload = json.loads(req.data.decode())
    assert sent_payload["generationConfig"]["maxOutputTokens"] == 512
    assert 0.2 <= sent_payload["generationConfig"]["temperature"] <= 0.3


def test_access_token_and_api_key_are_redacted(app, monkeypatch):
    calls = _fake_gemini(monkeypatch, OK_BODY)
    _post(
        app,
        {
            "message": (
                f"token saya {TEST_ONLY_TICKET_TOKEN} "
                f"dan key {TEST_ONLY_GEMINI_API_KEY}"
            ),
            "history": [{"role": "user", "text": TEST_ONLY_TICKET_TOKEN}],
        },
    )

    body_text = calls[0][0].data.decode()
    assert TEST_ONLY_TICKET_TOKEN not in body_text
    assert TEST_ONLY_GEMINI_API_KEY not in body_text


def test_redact_secrets_covers_password_cookie_session_and_token():
    lowercase_token = "abcdefghijklmnopqrstuv"
    secret_key = "a" * 64
    raw = (
        "password: hunter2\n"
        "kata sandi adalah rahasia123\n"
        "Cookie: session=abc123\n"
        "session_id=xyz789\n"
        "Authorization: Bearer bearer.secret.value\n"
        f"{secret_key} {lowercase_token} {TEST_ONLY_GEMINI_API_KEY}"
    )

    cleaned = service.redact_secrets(raw)

    for secret in (
        "hunter2",
        "rahasia123",
        "session=abc123",
        "xyz789",
        "bearer.secret.value",
        secret_key,
        lowercase_token,
        TEST_ONLY_GEMINI_API_KEY,
    ):
        assert secret not in cleaned
    assert "[kredensial disembunyikan]" in cleaned
    assert "[cookie disembunyikan]" in cleaned
    assert "[sesi disembunyikan]" in cleaned
    assert "[token disembunyikan]" in cleaned
    assert "[kunci disembunyikan]" in cleaned


def test_history_is_sanitized():
    assert service.MAX_HISTORY_ITEMS == 6
    assert service.MAX_HISTORY_ITEM_LENGTH == 1500
    assert service.MAX_OUTPUT_TOKENS == 512

    history = [
        {"role": "model", "text": "awal"},
        {"role": "system", "text": "x"},
        "rusak",
    ]
    history += [{"role": "user", "text": "x" * 2000} for _ in range(20)]
    contents = service.build_contents("baru", history)

    assert len(contents) == service.MAX_HISTORY_ITEMS + 1
    assert {item["role"] for item in contents} == {"user"}
    assert len(contents[0]["parts"][0]["text"]) == 1500


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"message": "  "},
        {"message": 5},
        {"message": "a" * 1001},
        {"message": "halo", "category_id": "abc"},
        {"message": "halo", "category_id": 999999},
        [],
    ],
)
def test_invalid_input(app, payload):
    assert _post(app, payload).status_code == 400


def test_body_size_limit_16kb_rejected(app):
    oversized = json.dumps({"message": "halo", "padding": "x" * 17000})
    resp = app.test_client().post(
        "/chatbot/pesan", data=oversized, content_type="application/json"
    )
    assert resp.status_code == 413
    assert resp.get_json()["error"]


def test_fallback_without_key(app):
    app.config["GEMINI_API_KEY"] = ""
    resp = _post(app, {"message": "pertanyaan bebas tanpa faq"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["source"] == "fallback"
    assert "/lapor" in data["reply"]


def test_rate_limit(app, monkeypatch):
    _fake_gemini(monkeypatch, OK_BODY)
    statuses = [
        _post(app, {"message": f"pertanyaan bebas {i}"}).status_code
        for i in range(11)
    ]
    assert statuses == [200] * 10 + [429]


def test_daily_quota_triggers_safe_fallback(app, monkeypatch):
    app.config["CHATBOT_MAX_REQUESTS_PER_DAY"] = 2
    calls = _fake_gemini(monkeypatch, OK_BODY)

    r1 = _post(app, {"message": "tanya satu"})
    r2 = _post(app, {"message": "tanya dua"})
    r3 = _post(app, {"message": "tanya tiga"})

    assert r1.get_json()["source"] == "ai"
    assert r2.get_json()["source"] == "ai"
    assert r3.status_code == 200
    assert r3.get_json()["source"] == "fallback"
    assert len(calls) == 2


def test_gemini_retry_policy_timeout_5xx_vs_429(monkeypatch):
    err_500 = urllib.error.HTTPError("u", 500, "x", {}, None)
    calls = _fake_gemini(monkeypatch, body=OK_BODY, errors=[err_500, None])
    reply = service.ask_gemini("hai", [], api_key="k", model="m", timeout=12)
    assert reply == "Halo!"
    assert len(calls) == 2

    err_429 = urllib.error.HTTPError("u", 429, "x", {}, None)
    calls_429 = _fake_gemini(monkeypatch, errors=[err_429])
    with pytest.raises(service.ChatbotError) as exc:
        service.ask_gemini("hai", [], api_key="k", model="m", timeout=12)
    assert exc.value.status_code == 503
    assert len(calls_429) == 1


@pytest.mark.parametrize("code", [429, 400, 500])
def test_upstream_http_error_returns_safe_fallback(app, monkeypatch, code):
    error = urllib.error.HTTPError("u", code, "x", {}, None)
    _fake_gemini(monkeypatch, error=error)
    response = _post(app, {"message": "pertanyaan bebas"})

    assert response.status_code == 200
    data = response.get_json()
    assert data["source"] == "fallback"
    assert TEST_ONLY_GEMINI_CONFIG_KEY not in response.get_data(as_text=True)


def test_timeout_and_empty_reply_return_safe_fallback(app, monkeypatch):
    _fake_gemini(monkeypatch, error=TimeoutError())
    r1 = _post(app, {"message": "tanya timeout"})
    assert r1.status_code == 200
    assert r1.get_json()["source"] == "fallback"

    _fake_gemini(monkeypatch, {"promptFeedback": {"blockReason": "SAFETY"}})
    r2 = _post(app, {"message": "tanya kosong"})
    assert r2.status_code == 200
    assert r2.get_json()["source"] == "fallback"


def test_csrf_required_returns_json(app):
    app.config["WTF_CSRF_ENABLED"] = True
    resp = _post(app, {"message": "hai"})
    assert resp.status_code == 400
    assert resp.is_json


def test_staff_rejected_on_chatbot_endpoints_json(app):
    admin = User(
        username="admin_chat_block",
        full_name="Admin Block",
        role="admin_sarpras",
        password_hash=PASSWORD_HASH,
        is_active=True,
    )
    db.session.add(admin)
    db.session.commit()

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = admin.id
        sess["role"] = admin.role

    r_post = client.post("/chatbot/pesan", json={"message": "hai"})
    r_faq = client.get("/chatbot/faq")
    assert r_post.status_code == 403 and r_post.is_json
    assert r_faq.status_code == 403 and r_faq.is_json


def test_widget_stays_active_without_api_key_and_shows_anon_note(app):
    client = app.test_client()
    html_with_key = client.get("/lacak").get_data(as_text=True)
    assert 'id="kf-chat"' in html_with_key
    assert 'id="kf-chat-category"' in html_with_key
    assert "Riwayat tidak disimpan." in html_with_key

    app.config["GEMINI_API_KEY"] = ""
    html_without_key = client.get("/lacak").get_data(as_text=True)
    assert 'id="kf-chat"' in html_without_key


def test_declared_oversized_content_length_rejected_before_buffering(app, monkeypatch):
    from flask.wrappers import Request

    def _forbid_get_data(self, *args, **kwargs):
        raise AssertionError("request.get_data tidak boleh dipanggil saat Content-Length > 16KB")

    monkeypatch.setattr(Request, "content_length", property(lambda self: 20000))
    monkeypatch.setattr(Request, "get_data", _forbid_get_data)
    resp = app.test_client().post(
        "/chatbot/pesan",
        data=b"{}",
        content_type="application/json",
    )
    assert resp.status_code == 413
    assert resp.is_json
