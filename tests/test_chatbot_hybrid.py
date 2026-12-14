"""Pengujian Hybrid AI Chatbot: FAQ-first, threshold, Gemini fallback, dan retensi 90 hari."""
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import runpy

import pytest
from sqlalchemy import delete, select
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.category import Category
from app.models.chat_log import ChatLog
from app.models.faq import FAQ
from app.models.user import User
from app.routes.chatbot import chatbot_daily_limiter, chatbot_limiter
from app.services import chatbot_service
from app.services.chat_log_service import (
    TRUNCATION_MARKER,
    get_admin_chat_logs_paginated,
    get_reporter_chat_logs_paginated,
    purge_expired_chat_logs,
    record_chat_log,
    truncate_answer_for_storage,
)
from app.services.faq_service import (
    FAQ_PROMPT_CONTEXT_LIMIT,
    get_active_faqs,
    get_faq_context_for_prompt,
    match_faq_from_list,
)

PASSWORD_HASH = generate_password_hash("Valid-Test-Pass-123!", method="scrypt")
SECRET_TICKET_TOKEN = "Ab3dEf6hIj9lMn2pQr5tUv"

def test_system_prompt_matches_fr14_and_category_reference():
    prompt = chatbot_service.SYSTEM_INSTRUCTION
    lowered = prompt.lower()

    assert "tidak ada pendaftaran publik" not in lowered
    assert "dibuat oleh pengelola" not in lowered
    assert "/auth/pelapor/daftar" in prompt
    assert "NIM 10 digit" in prompt

    for code, name in (
        ("K1", "Ruang kelas dan perabot"),
        ("K2", "Laboratorium dan perangkat"),
        ("K3", "Jaringan dan internet"),
        ("K4", "Kebersihan dan sanitasi"),
        ("K5", "Listrik, AC, dan penerangan"),
        ("K6", "Keamanan, parkir, dan akses"),
        ("K7", "Lainnya"),
    ):
        assert f"{code} {name}" in prompt


def test_reporter_chat_history_invalid_unicode_page_returns_200(app):
    client = app.test_client()
    reporter = User(
        username="pagination_reporter",
        full_name="Pagination Reporter",
        role="reporter",
        is_active=True,
    )
    db.session.add(reporter)
    db.session.commit()
    with client.session_transaction() as sess:
        sess["reporter_id"] = reporter.id

    resp = client.get("/chatbot/riwayat?page=%C2%B2")

    assert resp.status_code == 200


@pytest.fixture()
def app():
    from app import create_app

    chatbot_limiter.reset()
    chatbot_daily_limiter.reset()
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

    chatbot_limiter.reset()
    chatbot_daily_limiter.reset()


def _fake_faq(id_val: int, question: str, answer: str, keywords: str | None = None, sort_order: int = 0) -> FAQ:
    return FAQ(
        id=id_val,
        category_id=1,
        question=question,
        answer=answer,
        keywords=keywords,
        is_active=True,
        sort_order=sort_order,
    )


def test_faq_matching_exact_keyword_threshold_min_tokens_and_ambiguity():
    f1 = _fake_faq(1, "Cara reset wifi kampus", "Hubungi admin jaringan.", "wifi kampus", sort_order=2)
    f2 = _fake_faq(2, "Proyektor kelas mati total", "Periksa kabel HDMI dan daya proyektor.", "proyektor kelas", sort_order=1)

    # Exact keyword phrase menang
    m_exact = match_faq_from_list("kenapa wifi kampus tidak konek", [f1, f2])
    assert m_exact is not None
    assert m_exact.faq.id == 1
    assert m_exact.match_type == "exact_keyword"

    # Kurang dari 2 token konten ditolak
    assert match_faq_from_list("proyektor", [f2]) is None

    # Overlap lolos threshold >= 0.60 dan minimal 2 token
    f3 = _fake_faq(3, "Lampu kelas padam dan berkedip", "Laporkan ruang kelas ke /lapor.", None)
    m_overlap = match_faq_from_list("lampu kelas padam", [f3])
    assert m_overlap is not None and m_overlap.faq.id == 3 and m_overlap.score >= 0.60

    # Skor di bawah 0.60 ditolak
    assert match_faq_from_list("lampu gedung lantai empat rusak parah sekali hari ini", [f3]) is None

    # Ambigu (selisih top1 - top2 < 0.10) mengembalikan None agar fallback Gemini
    a1 = _fake_faq(10, "Meja kelas patah baut", "Jawaban meja.", None)
    a2 = _fake_faq(11, "Kursi kelas patah kaki", "Jawaban kursi.", None)
    assert match_faq_from_list("perabot kelas patah", [a1, a2]) is None


def test_faq_first_answers_without_network_or_api_key_and_respects_category(app, monkeypatch):
    def fail_urlopen(*args, **kwargs):
        raise AssertionError("Gemini tidak boleh dipanggil ketika FAQ cocok.")

    monkeypatch.setattr(chatbot_service.urllib.request, "urlopen", fail_urlopen)

    k3 = db.session.scalar(select(Category).where(Category.code == "K3"))
    k5 = db.session.scalar(select(Category).where(Category.code == "K5"))
    faq_wifi = FAQ(
        category_id=k3.id,
        question="Wi-Fi kampus tidak bisa login portal",
        answer="Pastikan login portal UHAMKA memakai NIM/NIP aktif.",
        keywords="login portal, wifi kampus",
        is_active=True,
        sort_order=1,
    )
    faq_ac = FAQ(
        category_id=k5.id,
        question="AC ruang kelas tidak dingin",
        answer="Laporkan nomor ruang pada /lapor kategori Listrik & AC.",
        keywords="ac panas, ac tidak dingin",
        is_active=True,
        sort_order=1,
    )
    db.session.add_all([faq_wifi, faq_ac])
    db.session.commit()

    client = app.test_client()
    # Filter kategori K5 -> FAQ Wi-Fi K3 tidak dipilih, jatuh ke fallback aman (tanpa API key)
    resp_wrong_cat = client.post(
        "/chatbot/pesan",
        json={"message": "wifi kampus tidak bisa login portal", "category_id": k5.id},
    )
    assert resp_wrong_cat.status_code == 200
    assert resp_wrong_cat.get_json()["source"] == "fallback"

    # Kategori K3 -> cocok FAQ tanpa menyentuh Gemini
    resp_hit = client.post(
        "/chatbot/pesan",
        json={"message": "wifi kampus tidak bisa login portal", "category_id": k3.id},
    )
    assert resp_hit.status_code == 200
    data = resp_hit.get_json()
    assert data["source"] == "faq"
    assert data["faq_id"] == faq_wifi.id
    assert data["category_id"] == k3.id

    # GET /chatbot/faq mengembalikan hanya FAQ aktif kategori terpilih
    list_resp = client.get(f"/chatbot/faq?category_id={k3.id}")
    assert list_resp.status_code == 200
    questions = [item["question"] for item in list_resp.get_json()["faqs"]]
    assert faq_wifi.question in questions
    assert faq_ac.question not in questions


def test_gemini_fallback_sends_faq_context_truncates_and_redacts_chat_log(app, monkeypatch):
    app.config["GEMINI_API_KEY"] = "kunci-hybrid-test"
    rep = User(
        username="hybrid_rep",
        full_name="Pelapor Hybrid",
        role="reporter",
        password_hash=PASSWORD_HASH,
        is_active=True,
    )
    k1 = db.session.scalar(select(Category).where(Category.code == "K1"))
    faq = FAQ(
        category_id=k1.id,
        question="Proyektor ruang kelas buram",
        answer="Laporkan ke /lapor dengan foto tampilan proyektor.",
        keywords="proyektor buram",
        is_active=True,
        sort_order=1,
    )
    db.session.add_all([rep, faq])
    db.session.commit()

    long_ai_reply = ("Kalimat informasi fasilitas kampus. " * 90).strip()
    captured_requests = []

    def fake_urlopen(request, timeout):
        captured_requests.append(request)
        return io.BytesIO(
            json.dumps(
                {"candidates": [{"content": {"parts": [{"text": long_ai_reply}]}}]}
            ).encode()
        )

    monkeypatch.setattr(chatbot_service.urllib.request, "urlopen", fake_urlopen)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["reporter_id"] = rep.id

    lowercase_token = "abcdefghijklmnopqrstuv"
    resp = client.post(
        "/chatbot/pesan",
        json={
            "message": (
                f"kursi patah token {SECRET_TICKET_TOKEN} {lowercase_token} "
                "password: hunter2 cookie: session=abc123"
            ),
            "category_id": k1.id,
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["source"] == "ai"
    assert len(data["reply"]) <= 2000
    assert data["reply"].endswith(TRUNCATION_MARKER)

    sent_json = captured_requests[0].data.decode()
    assert "[KONTEKS REFERENSI DATA]" in sent_json
    assert "Proyektor ruang kelas buram" in sent_json
    for secret in (SECRET_TICKET_TOKEN, lowercase_token, "hunter2", "abc123"):
        assert secret not in sent_json

    saved = db.session.scalar(select(ChatLog).where(ChatLog.reporter_id == rep.id))
    assert saved is not None
    for secret in (SECRET_TICKET_TOKEN, lowercase_token, "hunter2", "abc123"):
        assert secret not in saved.question
    assert "[token disembunyikan]" in saved.question
    assert "[kredensial disembunyikan]" in saved.question
    assert "[cookie disembunyikan]" in saved.question
    assert len(saved.answer) <= 2000


def test_truncate_answer_for_storage_preserves_short_and_marks_long():
    short = "Jawaban singkat."
    assert truncate_answer_for_storage(short) == short

    long_text = ("Kalimat uji retensi panjang. " * 100).strip()
    truncated = truncate_answer_for_storage(long_text, max_length=2000)
    assert len(truncated) <= 2000
    assert truncated.endswith(TRUNCATION_MARKER)


def test_90_day_retention_read_filter_and_purge_cli_89_90_91_days(app):
    rep = User(
        username="retention_rep",
        full_name="Pelapor Retensi",
        role="reporter",
        password_hash=PASSWORD_HASH,
        is_active=True,
    )
    db.session.add(rep)
    db.session.commit()

    fixed_now = datetime(2026, 11, 30, 18, 15, tzinfo=timezone.utc)
    log_89 = ChatLog(
        reporter_id=rep.id,
        question="Log 89 hari",
        answer="Tetap ada.",
        source="faq",
        created_at=fixed_now - timedelta(days=89),
    )
    log_90 = ChatLog(
        reporter_id=rep.id,
        question="Log tepat 90 hari",
        answer="Batas tepat 90 hari.",
        source="ai",
        created_at=fixed_now - timedelta(days=90),
    )
    log_91 = ChatLog(
        reporter_id=rep.id,
        question="Log 91 hari rahasia",
        answer="Harus terhapus.",
        source="fallback",
        created_at=fixed_now - timedelta(days=91),
    )
    db.session.add_all([log_89, log_90, log_91])
    db.session.commit()
    id_89, id_90, id_91 = log_89.id, log_90.id, log_91.id

    # Read filter wajib mengecualikan log 91 hari meskipun purge belum dijalankan
    rep_page = get_reporter_chat_logs_paginated(reporter_id=rep.id, now=fixed_now)
    admin_page = get_admin_chat_logs_paginated({}, now=fixed_now)
    assert {item.question for item in rep_page.items} == {
        "Log 89 hari",
        "Log tepat 90 hari",
    }
    assert {item.question for item in admin_page.items} >= {
        "Log 89 hari",
        "Log tepat 90 hari",
    }
    assert "Log 91 hari rahasia" not in {item.question for item in admin_page.items}

    # Purge menghapus log 91 hari saja, menjaga 89 & 90 hari, dan idempoten
    res1 = purge_expired_chat_logs(batch_size=1, now=fixed_now)
    assert res1["deleted_count"] == 1
    assert db.session.get(ChatLog, id_89) is not None
    assert db.session.get(ChatLog, id_90) is not None
    assert db.session.get(ChatLog, id_91) is None

    res2 = purge_expired_chat_logs(batch_size=500, now=fixed_now)
    assert res2["deleted_count"] == 0

    # Uji CLI purge-chat-logs langsung: output tidak mengandung isi pesan/PII
    old_cli = ChatLog(
        reporter_id=rep.id,
        question="Isi sensitif CLI test",
        answer="Jawaban sensitif",
        source="faq",
        created_at=fixed_now - timedelta(days=95),
    )
    db.session.add(old_cli)
    db.session.commit()

    runner = app.test_cli_runner()
    cli_res = runner.invoke(
        args=[
            "purge-chat-logs",
            "--batch-size",
            "500",
            "--now",
            fixed_now.strftime("%Y-%m-%dT%H:%M:%S"),
        ]
    )
    assert cli_res.exit_code == 0
    assert "deleted=1" in cli_res.output
    assert "Isi sensitif CLI test" not in cli_res.output
    assert "retention_rep" not in cli_res.output


def test_purge_cli_rejects_future_now(app):
    runner = app.test_cli_runner()
    future = (datetime.now(timezone.utc) + timedelta(days=1)).strftime(
        "%Y-%m-%dT%H:%M:%S"
    )
    cli_res = runner.invoke(args=["purge-chat-logs", "--now", future])
    assert cli_res.exit_code != 0
    assert "masa depan" in cli_res.output


def test_faq_context_is_bounded_to_candidates_and_prompt(app):
    cat = db.session.scalar(select(Category).where(Category.code == "K1"))
    faqs = [
        FAQ(
            category_id=cat.id,
            question=f"Pertanyaan konteks {i} proyektor",
            answer=f"Jawaban konteks {i}.",
            keywords=f"konteks{i}",
            is_active=True,
            sort_order=i,
        )
        for i in range(5)
    ]
    db.session.add_all(faqs)
    db.session.commit()

    bounded = get_active_faqs(category_id=cat.id, limit=2)
    assert len(bounded) == 2

    context = get_faq_context_for_prompt(
        "proyektor konteks", category_id=cat.id
    )
    assert len(context) == FAQ_PROMPT_CONTEXT_LIMIT
    assert FAQ_PROMPT_CONTEXT_LIMIT == 3


def test_record_chat_log_rejects_inconsistent_source_faq_id(app):
    rep = User(
        username="source_rep",
        full_name="Pelapor Source",
        role="reporter",
        password_hash=PASSWORD_HASH,
        is_active=True,
    )
    db.session.add(rep)
    db.session.commit()

    with pytest.raises(ValueError, match="wajib memiliki faq_id"):
        record_chat_log(
            reporter_id=rep.id,
            category_id=None,
            faq_id=None,
            question="q",
            answer="a",
            source="faq",
        )

    with pytest.raises(ValueError, match="tidak boleh memiliki faq_id"):
        record_chat_log(
            reporter_id=rep.id,
            category_id=None,
            faq_id=1,
            question="q",
            answer="a",
            source="ai",
        )


def test_retention_cannot_exceed_90_days(app):
    runner = app.test_cli_runner()
    cli_res = runner.invoke(args=["purge-chat-logs", "--retention-days", "91"])
    assert cli_res.exit_code != 0
    assert "1 sampai 90" in cli_res.output

    with pytest.raises(ValueError, match="1 sampai 90"):
        purge_expired_chat_logs(batch_size=500, retention_days=91)


def test_gunicorn_configs_default_to_single_worker(monkeypatch):
    monkeypatch.delenv("GUNICORN_WORKERS", raising=False)
    deploy_dir = Path(__file__).resolve().parents[1] / "deploy"

    for config_name in ("gunicorn.railway.conf.py", "gunicorn.conf.py"):
        namespace = runpy.run_path(str(deploy_dir / config_name))
        assert namespace["workers"] == 1
