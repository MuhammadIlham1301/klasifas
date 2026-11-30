"""Pengujian CRUD FAQ Admin Sarpras dan RBAC FR-12."""
import pytest
from sqlalchemy import delete, select
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.category import Category
from app.models.faq import FAQ
from app.models.user import User

PASSWORD_HASH = generate_password_hash("Valid-Test-Pass-123!", method="scrypt")


@pytest.fixture()
def app():
    from app import create_app

    test_app = create_app("testing")
    test_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    with test_app.app_context():
        baseline_faq_ids = set(db.session.scalars(select(FAQ.id)).all())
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


def _create_user(username: str, role: str) -> User:
    user = User(
        username=username,
        full_name=f"User {username}",
        role=role,
        password_hash=PASSWORD_HASH,
        is_active=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login_staff(client, user: User):
    with client.session_transaction() as sess:
        sess["user_id"] = user.id
        sess["role"] = user.role


def _login_reporter(client, user: User):
    with client.session_transaction() as sess:
        sess["reporter_id"] = user.id


def test_faq_admin_rbac_enforced(app):
    admin = _create_user("faq_admin", "admin_sarpras")
    teknisi = _create_user("faq_tech", "teknisi")
    pimpinan = _create_user("faq_lead", "pimpinan")
    reporter = _create_user("faq_rep", "reporter")

    client = app.test_client()
    assert client.get("/admin/chatbot/faq").status_code == 302

    _login_reporter(client, reporter)
    assert client.get("/admin/chatbot/faq").status_code == 302

    for non_admin in (teknisi, pimpinan):
        _login_staff(client, non_admin)
        assert client.get("/admin/chatbot/faq").status_code == 403
        assert client.get("/admin/chatbot/faq/baru").status_code == 403
        assert client.post("/admin/chatbot/faq/baru", data={}).status_code == 403

    _login_staff(client, admin)
    resp = client.get("/admin/chatbot/faq")
    assert resp.status_code == 200
    assert "Tambah FAQ" in resp.get_data(as_text=True)


def test_faq_crud_soft_delete_and_xss_escaping(app):
    admin = _create_user("faq_editor", "admin_sarpras")
    cat = db.session.scalar(select(Category).where(Category.code == "K3"))
    assert cat is not None

    client = app.test_client()
    _login_staff(client, admin)

    xss_q = "Kenapa Wi-Fi putus <script>alert(1)</script>?"
    create_resp = client.post(
        "/admin/chatbot/faq/baru",
        data={
            "category_id": str(cat.id),
            "question": xss_q,
            "answer": "Silakan lapor melalui menu Buat Laporan beserta nama ruang.",
            "keywords": "wifi putus, portal internet",
            "sort_order": "5",
            "is_active": "on",
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    body = create_resp.get_data(as_text=True)
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body

    faq = db.session.scalar(select(FAQ).where(FAQ.question == xss_q))
    assert faq is not None
    assert faq.is_active is True
    assert faq.sort_order == 5

    edit_resp = client.post(
        f"/admin/chatbot/faq/{faq.id}/ubah",
        data={
            "category_id": str(cat.id),
            "question": "Wi-Fi kampus tidak bisa login",
            "answer": "Coba sambung ulang lalu catat nomor ruang di formulir laporan.",
            "keywords": "wifi, login portal",
            "sort_order": "2",
            "is_active": "on",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    db.session.refresh(faq)
    assert faq.question == "Wi-Fi kampus tidak bisa login"
    assert faq.sort_order == 2

    for _ in range(2):
        toggle_resp = client.post(
            f"/admin/chatbot/faq/{faq.id}/status",
            data={"is_active": "0"},
            follow_redirects=True,
        )
        assert toggle_resp.status_code == 200
        db.session.refresh(faq)
        assert faq.is_active is False

    for _ in range(2):
        activate_resp = client.post(
            f"/admin/chatbot/faq/{faq.id}/status",
            data={"is_active": "1"},
            follow_redirects=True,
        )
        assert activate_resp.status_code == 200
        db.session.refresh(faq)
        assert faq.is_active is True

    invalid_resp = client.post(
        f"/admin/chatbot/faq/{faq.id}/status",
        data={"is_active": "maybe"},
    )
    assert invalid_resp.status_code == 400
    db.session.refresh(faq)
    assert faq.is_active is True


def test_faq_duplicate_question_rejected_within_category(app):
    admin = _create_user("faq_dup_admin", "admin_sarpras")
    cat = db.session.scalar(select(Category).where(Category.code == "K1"))
    question = "Uji duplikat 9041 proyektor?"
    payload = {
        "category_id": str(cat.id),
        "question": question,
        "answer": "Jawaban uji duplikat.",
        "is_active": "on",
    }

    client = app.test_client()
    _login_staff(client, admin)

    first = client.post("/admin/chatbot/faq/baru", data=payload)
    assert first.status_code == 302

    second = client.post(
        "/admin/chatbot/faq/baru",
        data={**payload, "question": "  uji duplikat 9041 proyektor?  "},
    )
    assert second.status_code == 400
    assert "sudah ada pada kategori ini" in second.get_data(as_text=True)

    faq = db.session.scalar(select(FAQ).where(FAQ.question == question))
    assert faq is not None

    edit = client.post(
        f"/admin/chatbot/faq/{faq.id}/ubah",
        data={**payload, "question": question},
    )
    assert edit.status_code == 302


def test_faq_validation_limits_and_csrf(app):
    admin = _create_user("faq_val", "admin_sarpras")
    cat = db.session.scalar(select(Category).where(Category.code == "K1"))
    assert cat is not None

    client = app.test_client()
    _login_staff(client, admin)

    # Batas 200 / 1000 / 500 / 20 term / 40 char
    bad_payloads = [
        {"category_id": "999999", "question": "Q", "answer": "A"},
        {"category_id": str(cat.id), "question": "q" * 201, "answer": "A"},
        {"category_id": str(cat.id), "question": "Q", "answer": "a" * 1001},
        {
            "category_id": str(cat.id),
            "question": "Q",
            "answer": "A",
            "keywords": ", ".join(f"k{i}" for i in range(21)),
        },
        {
            "category_id": str(cat.id),
            "question": "Q",
            "answer": "A",
            "keywords": "x" * 41,
        },
        {"category_id": str(cat.id), "question": "Q", "answer": "A", "sort_order": "-1"},
    ]
    for payload in bad_payloads:
        resp = client.post("/admin/chatbot/faq/baru", data=payload)
        assert resp.status_code == 400

    app.config["WTF_CSRF_ENABLED"] = True
    csrf_resp = client.post(
        "/admin/chatbot/faq/baru",
        data={"category_id": str(cat.id), "question": "Q", "answer": "A"},
    )
    assert csrf_resp.status_code == 400


def test_official_categories_remain_read_only(app):
    admin = _create_user("faq_cat_guard", "admin_sarpras")
    client = app.test_client()
    _login_staff(client, admin)

    assert client.post("/admin/chatbot/categories", data={"code": "K8"}).status_code == 404
    codes = set(db.session.scalars(select(Category.code)).all())
    assert codes == {"K1", "K2", "K3", "K4", "K5", "K6", "K7"}


def test_faq_search_escapes_sql_like_wildcards(app):
    admin = _create_user("faq_escape_admin", "admin_sarpras")
    cat = db.session.scalar(select(Category).where(Category.code == "K1"))
    exact_faq = FAQ(
        category_id=cat.id,
        question="Diskon 100% ruang_lab?",
        answer="Ya, tersedia untuk praktikum.",
        is_active=True,
    )
    other_faq = FAQ(
        category_id=cat.id,
        question="Jadwal perawatan AC kelas reguler",
        answer="Setiap akhir pekan.",
        is_active=True,
    )
    db.session.add_all([exact_faq, other_faq])
    db.session.commit()

    client = app.test_client()
    _login_staff(client, admin)

    percent_html = client.get("/admin/chatbot/faq?keyword=%25").get_data(as_text=True)
    assert "Diskon 100% ruang_lab?" in percent_html
    assert "Jadwal perawatan AC kelas reguler" not in percent_html

    underscore_html = client.get("/admin/chatbot/faq?keyword=_").get_data(as_text=True)
    assert "Diskon 100% ruang_lab?" in underscore_html
    assert "Jadwal perawatan AC kelas reguler" not in underscore_html


def test_faq_deactivate_uses_confirmation_modal_and_csrf(app):
    admin = _create_user("faq_modal_admin", "admin_sarpras")
    cat = db.session.scalar(select(Category).where(Category.code == "K1"))
    faq = FAQ(
        category_id=cat.id,
        question="Prosedur pinjam proyektor aula?",
        answer="Ajukan melalui Admin Sarpras.",
        is_active=True,
    )
    db.session.add(faq)
    db.session.commit()

    client = app.test_client()
    _login_staff(client, admin)

    html = client.get("/admin/chatbot/faq").get_data(as_text=True)
    assert f'data-bs-target="#deactivate-faq-modal-{faq.id}"' in html
    assert "Konfirmasi Nonaktifkan FAQ" in html
    assert "onclick=" not in html.lower()
    assert "onsubmit=" not in html.lower()

    resp = client.post(
        f"/admin/chatbot/faq/{faq.id}/status",
        data={"is_active": "0"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    db.session.refresh(faq)
    assert faq.is_active is False
