"""Pengujian akses Chat Log, anti-IDOR, masking identitas, dan isolasi menu (FR-13)."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, select
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.category import Category
from app.models.chat_log import ChatLog
from app.models.faq import FAQ
from app.models.user import User

PASSWORD_HASH = generate_password_hash("Valid-Test-Pass-123!", method="scrypt")


@pytest.fixture()
def app():
    from app import create_app

    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, GEMINI_API_KEY="")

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


def _create_user(username: str, full_name: str, role: str) -> User:
    user = User(
        username=username,
        full_name=full_name,
        role=role,
        password_hash=PASSWORD_HASH,
        is_active=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login_staff(client, user: User):
    with client.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = user.id
        sess["role"] = user.role


def _login_reporter(client, user: User):
    with client.session_transaction() as sess:
        sess.clear()
        sess["reporter_id"] = user.id


def test_anonymous_chat_is_not_persisted_and_cannot_open_history(app):
    client = app.test_client()
    before_count = len(db.session.scalars(select(ChatLog.id)).all())

    resp = client.post("/chatbot/pesan", json={"message": "pertanyaan anonim tanpa login"})
    assert resp.status_code == 200

    after_count = len(db.session.scalars(select(ChatLog.id)).all())
    assert after_count == before_count

    hist = client.get("/chatbot/riwayat")
    assert hist.status_code == 302
    assert "/auth/pelapor/login" in hist.headers["Location"]


def test_reporter_history_ownership_and_forged_reporter_id_ignored(app):
    rep_a = _create_user("rep_alpha", "Pelapor Alpha", "reporter")
    rep_b = _create_user("rep_beta", "Pelapor Beta", "reporter")
    cat = db.session.scalar(select(Category).where(Category.code == "K1"))

    log_a = ChatLog(
        reporter_id=rep_a.id,
        category_id=cat.id,
        question="Pertanyaan rahasia Alpha?",
        answer="Jawaban untuk Alpha.",
        source="fallback",
    )
    log_b = ChatLog(
        reporter_id=rep_b.id,
        category_id=cat.id,
        question="Pertanyaan rahasia Beta?",
        answer="Jawaban untuk Beta.",
        source="faq",
    )
    db.session.add_all([log_a, log_b])
    db.session.commit()

    client = app.test_client()
    _login_reporter(client, rep_a)

    # Coba manipulasi reporter_id via request payload chatbot & query string
    post_resp = client.post(
        "/chatbot/pesan",
        json={"message": "pertanyaan baru alpha", "reporter_id": rep_b.id},
    )
    assert post_resp.status_code == 200
    saved_logs = db.session.scalars(
        select(ChatLog).where(ChatLog.question == "pertanyaan baru alpha")
    ).all()
    assert len(saved_logs) == 1
    assert saved_logs[0].reporter_id == rep_a.id

    hist_resp = client.get(f"/chatbot/riwayat?reporter_id={rep_b.id}")
    assert hist_resp.status_code == 200
    html = hist_resp.get_data(as_text=True)
    assert "Pertanyaan rahasia Alpha?" in html
    assert "Pertanyaan rahasia Beta?" not in html


def test_staff_roles_rbac_on_chat_logs_and_ui_isolation(app):
    admin = _create_user("cl_admin", "Admin Sarpras", "admin_sarpras")
    teknisi = _create_user("cl_tech", "Teknisi Lapangan", "teknisi")
    pimpinan = _create_user("cl_lead", "Pimpinan FTII", "pimpinan")
    rep = _create_user("cl_rep", "Nama Lengkap Rahasia", "reporter")

    log_entry = ChatLog(
        reporter_id=rep.id,
        question="Lampu ruang 301 mati",
        answer="Silakan laporkan ke /lapor.",
        source="fallback",
    )
    deleted_rep_log = ChatLog(
        reporter_id=None,
        question="Pertanyaan akun terhapus",
        answer="Jawaban aman.",
        source="ai",
    )
    db.session.add_all([log_entry, deleted_rep_log])
    db.session.commit()

    client = app.test_client()

    # Teknisi & Pimpinan ditolak di server pada seluruh endpoint Chat Log & FAQ & riwayat
    for staff in (teknisi, pimpinan):
        _login_staff(client, staff)
        assert client.get("/admin/chatbot/chat-log").status_code == 403
        assert client.get(f"/admin/chatbot/chat-log/{log_entry.id}").status_code == 403
        assert client.get("/chatbot/riwayat").status_code == 403

    # Teknisi & Pimpinan tidak melihat menu Chat Log, FAQ, atau widget chatbot
    _login_staff(client, teknisi)
    tech_html = client.get("/teknisi/tiket").get_data(as_text=True)
    assert "/admin/chatbot/" not in tech_html
    assert 'id="kf-chat"' not in tech_html

    _login_staff(client, pimpinan)
    lead_html = client.get("/dashboard/").get_data(as_text=True)
    assert "/admin/chatbot/" not in lead_html
    assert 'id="kf-chat"' not in lead_html

    # Admin Sarpras melihat daftar: hanya username (tanpa full_name), NULL -> "Pelapor dihapus"
    _login_staff(client, admin)
    assert client.get("/chatbot/riwayat").status_code == 403
    list_resp = client.get("/admin/chatbot/chat-log")
    assert list_resp.status_code == 200
    list_html = list_resp.get_data(as_text=True)
    assert "cl_rep" in list_html
    assert "Nama Lengkap Rahasia" not in list_html
    assert "Pelapor dihapus" in list_html

    # Detail menampilkan full_name + username dan bersifat read-only
    detail_resp = client.get(f"/admin/chatbot/chat-log/{log_entry.id}")
    assert detail_resp.status_code == 200
    detail_html = detail_resp.get_data(as_text=True)
    assert "Nama Lengkap Rahasia (cl_rep)" in detail_html
    assert client.post(f"/admin/chatbot/chat-log/{log_entry.id}", data={}).status_code == 405

    # Log > 90 hari tidak tampil pada daftar/detail Admin maupun Pelapor
    old_log = ChatLog(
        reporter_id=rep.id,
        question="Log lama 95 hari",
        answer="Jawaban lama.",
        source="faq",
        created_at=datetime.now(timezone.utc) - timedelta(days=95),
    )
    db.session.add(old_log)
    db.session.commit()

    assert client.get(f"/admin/chatbot/chat-log/{old_log.id}").status_code == 404
    assert "Log lama 95 hari" not in client.get("/admin/chatbot/chat-log").get_data(as_text=True)


def test_admin_chat_log_search_escapes_like_wildcards_and_db_failure_safe(app, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    from app.services.chat_log_service import record_chat_log

    admin = _create_user("log_escape_admin", "Admin Escape", "admin_sarpras")
    rep = _create_user("log_escape_rep", "Pelapor Escape", "reporter")
    special_log = ChatLog(
        reporter_id=rep.id,
        question="Beban listrik 100% panel_utama?",
        answer="Sudah dicek teknisi.",
        source="faq",
    )
    normal_log = ChatLog(
        reporter_id=rep.id,
        question="Lampu koridor lantai dua mati",
        answer="Silakan buat laporan resmi.",
        source="faq",
    )
    db.session.add_all([special_log, normal_log])
    db.session.commit()

    client = app.test_client()
    _login_staff(client, admin)

    percent_html = client.get("/admin/chatbot/chat-log?keyword=%25").get_data(as_text=True)
    assert "Beban listrik 100% panel_utama?" in percent_html
    assert "Lampu koridor lantai dua mati" not in percent_html

    underscore_html = client.get("/admin/chatbot/chat-log?keyword=_").get_data(as_text=True)
    assert "Beban listrik 100% panel_utama?" in underscore_html
    assert "Lampu koridor lantai dua mati" not in underscore_html

    def _raise_commit():
        raise SQLAlchemyError("simulated commit failure")

    monkeypatch.setattr(db.session, "commit", _raise_commit)
    saved = record_chat_log(
        reporter_id=rep.id,
        category_id=None,
        faq_id=None,
        question="Uji gagal commit?",
        answer="Harus aman tanpa crash.",
        source="fallback",
    )
    assert saved is None
    monkeypatch.undo()
    # Session tetap bersih setelah rollback (tidak PendingRollbackError)
    assert db.session.scalar(select(ChatLog.id).where(ChatLog.id == special_log.id)) == special_log.id
