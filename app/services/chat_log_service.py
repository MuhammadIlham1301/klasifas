"""Layanan Chat Log terproteksi dan retensi otomatis 90 hari (FR-13)."""
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta, timezone
import logging
import time as monotonic_time
from typing import Any

from flask_sqlalchemy.pagination import Pagination
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.category import Category
from app.models.chat_log import (
    CHAT_LOG_ANSWER_MAX_LENGTH,
    CHAT_LOG_QUESTION_MAX_LENGTH,
    CHAT_LOG_SOURCES,
    ChatLog,
)
from app.services.chatbot_service import redact_secrets
from app.services.faq_service import build_ilike_pattern

logger = logging.getLogger(__name__)

CHAT_LOG_RETENTION_DAYS = 90
DEFAULT_PURGE_BATCH_SIZE = 500
MIN_PURGE_BATCH_SIZE = 1
MAX_PURGE_BATCH_SIZE = 1000
MAX_PAGE = 10_000
TRUNCATION_MARKER = " [jawaban dipotong karena batas panjang]"


def get_retention_cutoff(
    *, now: datetime | None = None, retention_days: int = CHAT_LOG_RETENTION_DAYS
) -> datetime:
    """Hitung batas waktu retensi 90 hari dalam UTC."""
    current = now if now is not None else datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current - timedelta(days=retention_days)


def truncate_answer_for_storage(
    answer: str, max_length: int = CHAT_LOG_ANSWER_MAX_LENGTH
) -> str:
    """
    Batasi jawaban maksimal 2000 karakter.
    Jika melebihi batas, potong pada batas kalimat terdekat lalu beri penanda.
    """
    clean = (answer or "").strip()
    if len(clean) <= max_length:
        return clean

    limit = max(1, max_length - len(TRUNCATION_MARKER))
    candidate = clean[:limit]

    # Cari akhir kalimat terdekat pada paruh kedua agar pemotongan tetap bermakna.
    min_sentence_idx = limit // 2
    best_split = -1
    for separator in (". ", "! ", "? ", "\n", "."):
        idx = candidate.rfind(separator)
        if idx >= min_sentence_idx:
            end_pos = idx + (1 if separator.startswith((".", "!", "?")) else 0)
            if end_pos > best_split:
                best_split = end_pos

    if best_split == -1:
        space_idx = candidate.rfind(" ")
        best_split = space_idx if space_idx >= min_sentence_idx else limit

    return candidate[:best_split].rstrip() + TRUNCATION_MARKER


def record_chat_log(
    *,
    reporter_id: int | None,
    category_id: int | None,
    faq_id: int | None,
    question: str,
    answer: str,
    source: str,
) -> ChatLog | None:
    """
    Simpan Chat Log untuk Pelapor login.
    Pengunjung anonim (reporter_id is None) TIDAK pernah disimpan.
    """
    if reporter_id is None:
        return None

    if source not in CHAT_LOG_SOURCES:
        raise ValueError(f"Sumber Chat Log '{source}' tidak valid.")
    if source == "faq" and faq_id is None:
        raise ValueError("Chat Log bersumber FAQ wajib memiliki faq_id.")
    if source != "faq" and faq_id is not None:
        raise ValueError(
            "Chat Log non-FAQ tidak boleh memiliki faq_id."
        )

    clean_question = redact_secrets((question or "").strip())[:CHAT_LOG_QUESTION_MAX_LENGTH]
    clean_answer = truncate_answer_for_storage(redact_secrets((answer or "").strip()))
    if not clean_question or not clean_answer:
        return None

    entry = ChatLog(
        reporter_id=reporter_id,
        category_id=category_id,
        faq_id=faq_id,
        question=clean_question,
        answer=clean_answer,
        source=source,
    )
    db.session.add(entry)
    try:
        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.error("Gagal menyimpan Chat Log (%s).", type(exc).__name__)
        return None
    return entry


def get_reporter_chat_logs_paginated(
    *,
    reporter_id: int,
    page: int = 1,
    per_page: int = 20,
    now: datetime | None = None,
) -> Pagination:
    """Ambil Chat Log milik Pelapor terautentikasi saja (maksimal 90 hari terakhir)."""
    cutoff = get_retention_cutoff(now=now)
    safe_page = min(max(1, page), MAX_PAGE)
    safe_per_page = min(max(1, per_page), 50)
    stmt = (
        select(ChatLog)
        .options(joinedload(ChatLog.category), joinedload(ChatLog.faq))
        .where(
            ChatLog.reporter_id == reporter_id,
            ChatLog.created_at >= cutoff,
        )
        .order_by(ChatLog.created_at.desc(), ChatLog.id.desc())
    )
    return db.paginate(stmt, page=safe_page, per_page=safe_per_page, error_out=False)


def parse_admin_chat_log_filters(
    raw_params: Mapping[str, str | None], categories: Sequence[Category]
) -> tuple[dict[str, Any] | None, dict[str, str]]:
    """Validasi filter pencarian dan paginasi Chat Log Admin Sarpras."""
    errors: dict[str, str] = {}
    validated: dict[str, Any] = {}

    valid_cat_ids = {c.id for c in categories}
    raw_cat = (raw_params.get("category_id") or "").strip()
    if not raw_cat or raw_cat.lower() in {"all", "semua"}:
        validated["category_id"] = None
    elif not raw_cat.isdigit() or int(raw_cat) not in valid_cat_ids:
        errors["category_id"] = "Filter kategori tidak valid."
    else:
        validated["category_id"] = int(raw_cat)

    raw_source = (raw_params.get("source") or "").strip().lower()
    if not raw_source or raw_source in {"all", "semua"}:
        validated["source"] = None
    elif raw_source in CHAT_LOG_SOURCES:
        validated["source"] = raw_source
    else:
        errors["source"] = "Filter sumber harus faq, ai, fallback, atau semua."

    date_from_val: date | None = None
    date_to_val: date | None = None
    raw_from = (raw_params.get("date_from") or "").strip()
    raw_to = (raw_params.get("date_to") or "").strip()
    if raw_from:
        try:
            date_from_val = date.fromisoformat(raw_from)
        except ValueError:
            errors["date_from"] = "Format tanggal mulai harus YYYY-MM-DD."
    if raw_to:
        try:
            date_to_val = date.fromisoformat(raw_to)
        except ValueError:
            errors["date_to"] = "Format tanggal akhir harus YYYY-MM-DD."
    if date_from_val and date_to_val and date_from_val > date_to_val:
        errors["date_range"] = "Tanggal mulai tidak boleh melebihi tanggal akhir."
    validated["date_from"] = date_from_val
    validated["date_to"] = date_to_val

    raw_kw = (raw_params.get("keyword") or "").strip()
    if len(raw_kw) > 100:
        errors["keyword"] = "Kata kunci pencarian maksimal 100 karakter."
    else:
        validated["keyword"] = raw_kw or None

    raw_page = str(raw_params.get("page") or "").strip()
    if not raw_page:
        validated["page"] = 1
    elif (
        not raw_page.isascii()
        or not raw_page.isdigit()
        or len(raw_page) > len(str(MAX_PAGE))
    ):
        errors["page"] = f"Nomor halaman harus antara 1 sampai {MAX_PAGE}."
    else:
        page_val = int(raw_page)
        if page_val < 1 or page_val > MAX_PAGE:
            errors["page"] = f"Nomor halaman harus antara 1 sampai {MAX_PAGE}."
        else:
            validated["page"] = page_val

    raw_per_page = str(raw_params.get("per_page") or "").strip()
    if not raw_per_page:
        validated["per_page"] = 20
    elif (
        not raw_per_page.isascii()
        or not raw_per_page.isdigit()
        or len(raw_per_page) > len("50")
    ):
        errors["per_page"] = "Jumlah data per halaman harus antara 1 sampai 50."
    else:
        per_page_val = int(raw_per_page)
        if per_page_val < 1 or per_page_val > 50:
            errors["per_page"] = "Jumlah data per halaman harus antara 1 sampai 50."
        else:
            validated["per_page"] = per_page_val

    if errors:
        return None, errors
    return validated, {}


def get_admin_chat_logs_paginated(
    filters: Mapping[str, Any], *, now: datetime | None = None
) -> Pagination:
    """Ambil seluruh Chat Log terfilter untuk Admin Sarpras (retensi 90 hari)."""
    cutoff = get_retention_cutoff(now=now)
    stmt = (
        select(ChatLog)
        .options(
            joinedload(ChatLog.reporter),
            joinedload(ChatLog.category),
            joinedload(ChatLog.faq),
        )
        .where(ChatLog.created_at >= cutoff)
        .order_by(ChatLog.created_at.desc(), ChatLog.id.desc())
    )

    if filters.get("category_id") is not None:
        stmt = stmt.where(ChatLog.category_id == filters["category_id"])
    if filters.get("source"):
        stmt = stmt.where(ChatLog.source == filters["source"])
    if filters.get("date_from"):
        start_dt = datetime.combine(filters["date_from"], time.min, tzinfo=timezone.utc)
        stmt = stmt.where(ChatLog.created_at >= start_dt)
    if filters.get("date_to"):
        end_dt = datetime.combine(
            filters["date_to"] + timedelta(days=1), time.min, tzinfo=timezone.utc
        )
        stmt = stmt.where(ChatLog.created_at < end_dt)
    if filters.get("keyword"):
        pattern = build_ilike_pattern(filters["keyword"])
        stmt = stmt.where(
            or_(
                ChatLog.question.ilike(pattern, escape="\\"),
                ChatLog.answer.ilike(pattern, escape="\\"),
            )
        )

    return db.paginate(
        stmt,
        page=filters.get("page", 1),
        per_page=filters.get("per_page", 20),
        error_out=False,
    )


def get_admin_chat_log_by_id(
    log_id: int, *, now: datetime | None = None
) -> ChatLog | None:
    """Ambil satu entri Chat Log aktif (dalam masa retensi 90 hari) untuk detail Admin."""
    cutoff = get_retention_cutoff(now=now)
    return db.session.scalar(
        select(ChatLog)
        .options(
            joinedload(ChatLog.reporter),
            joinedload(ChatLog.category),
            joinedload(ChatLog.faq),
        )
        .where(ChatLog.id == log_id, ChatLog.created_at >= cutoff)
    )


def format_reporter_list_label(log: ChatLog) -> str:
    """Daftar Chat Log Admin hanya menampilkan username (atau 'Pelapor dihapus')."""
    if log.reporter is None:
        return "Pelapor dihapus"
    return log.reporter.username


def format_reporter_detail_label(log: ChatLog) -> str:
    """Detail Chat Log Admin hanya menampilkan full_name dan username."""
    if log.reporter is None:
        return "Pelapor dihapus"
    return f"{log.reporter.full_name} ({log.reporter.username})"


def purge_expired_chat_logs(
    *,
    batch_size: int = DEFAULT_PURGE_BATCH_SIZE,
    retention_days: int = CHAT_LOG_RETENTION_DAYS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Hapus fisik Chat Log yang melewati masa retensi 90 hari secara bertahap.

    Idempoten dan hanya mencatat metadata agregat (jumlah, cutoff, durasi) tanpa
    isi pesan maupun identitas pelapor.
    """
    if batch_size < MIN_PURGE_BATCH_SIZE or batch_size > MAX_PURGE_BATCH_SIZE:
        raise ValueError(
            f"Ukuran batch harus antara {MIN_PURGE_BATCH_SIZE} sampai {MAX_PURGE_BATCH_SIZE}."
        )
    if retention_days < 1 or retention_days > CHAT_LOG_RETENTION_DAYS:
        raise ValueError(
            f"Retention days harus antara 1 sampai {CHAT_LOG_RETENTION_DAYS} hari."
        )

    started = monotonic_time.monotonic()
    cutoff = get_retention_cutoff(now=now, retention_days=retention_days)
    total_deleted = 0
    batches = 0

    while True:
        expired_ids = db.session.scalars(
            select(ChatLog.id)
            .where(ChatLog.created_at < cutoff)
            .order_by(ChatLog.id.asc())
            .limit(batch_size)
        ).all()
        if not expired_ids:
            break

        result = db.session.execute(
            delete(ChatLog).where(ChatLog.id.in_(expired_ids))
        )
        db.session.commit()
        total_deleted += result.rowcount or len(expired_ids)
        batches += 1

    duration_ms = round((monotonic_time.monotonic() - started) * 1000, 2)
    logger.info(
        "Purge chat logs selesai: deleted=%d cutoff=%s batches=%d duration_ms=%.2f",
        total_deleted,
        cutoff.isoformat(),
        batches,
        duration_ms,
    )
    return {
        "deleted_count": total_deleted,
        "cutoff": cutoff.isoformat(),
        "batches": batches,
        "duration_ms": duration_ms,
    }
