"""Layanan pengelolaan dan pencocokan FAQ per kategori K1-K7 (FR-11, FR-12)."""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import re
from typing import Any

from flask_sqlalchemy.pagination import Pagination
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.category import Category
from app.models.faq import (
    FAQ,
    FAQ_ANSWER_MAX_LENGTH,
    FAQ_KEYWORD_MAX_TERM_LENGTH,
    FAQ_KEYWORD_MAX_TERMS,
    FAQ_KEYWORDS_MAX_LENGTH,
    FAQ_QUESTION_MAX_LENGTH,
)

FAQ_SCORE_THRESHOLD = 0.60
FAQ_MIN_CONTENT_TOKENS = 2
FAQ_AMBIGUITY_MARGIN = 0.10
FAQ_CONTEXT_CANDIDATE_LIMIT = 50
FAQ_PROMPT_CONTEXT_LIMIT = 3
MAX_PAGE = 10_000

# Stopword Bahasa Indonesia minimal untuk pencocokan token konten (tanpa dependency baru).
_STOPWORDS = frozenset(
    {
        "ada",
        "adalah",
        "aku",
        "anda",
        "apa",
        "apakah",
        "atau",
        "bagaimana",
        "bila",
        "bisa",
        "dan",
        "dapat",
        "dari",
        "dengan",
        "di",
        "dong",
        "gimana",
        "ingin",
        "ini",
        "itu",
        "jika",
        "kah",
        "kalau",
        "kami",
        "kamu",
        "ke",
        "kita",
        "kok",
        "lah",
        "mau",
        "mohon",
        "nih",
        "pada",
        "pun",
        "saya",
        "sih",
        "sudah",
        "telah",
        "tolong",
        "untuk",
        "ya",
        "yang",
    }
)


class FAQValidationError(ValueError):
    """Kesalahan validasi input FAQ per field."""

    def __init__(self, errors: dict[str, str]):
        super().__init__("Data FAQ tidak valid.")
        self.errors = errors


@dataclass(frozen=True)
class FAQMatchResult:
    """Hasil pencocokan FAQ deterministik."""

    faq: FAQ
    score: float
    match_type: str  # "exact_keyword" | "overlap"


def _normalize_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def tokenize_content(text: str) -> set[str]:
    """Ekstrak token konten bermakna menggunakan Python standar."""
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {t for t in tokens if len(t) >= 2 and t not in _STOPWORDS}


def parse_keywords(raw: str | None) -> list[str]:
    """Pecah teks keyword menjadi daftar term ternormalisasi yang unik."""
    if not raw:
        return []
    seen: set[str] = set()
    terms: list[str] = []
    for part in re.split(r"[,;\n]+", raw):
        clean = " ".join(part.strip().lower().split())
        if clean and clean not in seen:
            seen.add(clean)
            terms.append(clean)
    return terms


def validate_faq_input(
    form: Mapping[str, str],
    active_categories: Sequence[Category],
    *,
    faq_id: int | None = None,
) -> dict[str, Any]:
    """Validasi form FAQ server-side sesuai aturan FR-12 dan batas panjang final."""
    errors: dict[str, str] = {}

    category_raw = (form.get("category_id") or "").strip()
    question = (form.get("question") or "").strip()
    answer = (form.get("answer") or "").strip()
    keywords_raw = (form.get("keywords") or "").strip()
    sort_order_raw = (form.get("sort_order") or "0").strip()
    is_active_raw = form.get("is_active")

    active_ids = {c.id for c in active_categories if c.is_active}
    category_id: int | None = None
    if not category_raw:
        errors["category_id"] = "Kategori resmi wajib dipilih."
    elif not category_raw.isdigit():
        errors["category_id"] = "Kategori yang dipilih tidak valid."
    else:
        candidate = int(category_raw)
        if candidate not in active_ids:
            errors["category_id"] = "Kategori harus termasuk kategori aktif K1-K7."
        else:
            category_id = candidate

    if not question:
        errors["question"] = "Pertanyaan FAQ wajib diisi."
    elif len(question) > FAQ_QUESTION_MAX_LENGTH:
        errors["question"] = (
            f"Pertanyaan FAQ maksimal {FAQ_QUESTION_MAX_LENGTH} karakter."
        )
    elif category_id is not None:
        duplicate_stmt = select(FAQ.question).where(
            FAQ.category_id == category_id
        )
        if faq_id is not None:
            duplicate_stmt = duplicate_stmt.where(FAQ.id != faq_id)
        normalized_question = _normalize_text(question)
        for existing_question in db.session.scalars(duplicate_stmt):
            if _normalize_text(existing_question) == normalized_question:
                errors["question"] = (
                    "FAQ dengan pertanyaan yang sama sudah ada pada kategori ini."
                )
                break

    if not answer:
        errors["answer"] = "Jawaban FAQ wajib diisi."
    elif len(answer) > FAQ_ANSWER_MAX_LENGTH:
        errors["answer"] = (
            f"Jawaban FAQ maksimal {FAQ_ANSWER_MAX_LENGTH} karakter."
        )

    normalized_keywords: str | None = None
    if keywords_raw:
        if len(keywords_raw) > FAQ_KEYWORDS_MAX_LENGTH:
            errors["keywords"] = (
                f"Keyword maksimal {FAQ_KEYWORDS_MAX_LENGTH} karakter."
            )
        else:
            terms = parse_keywords(keywords_raw)
            if len(terms) > FAQ_KEYWORD_MAX_TERMS:
                errors["keywords"] = (
                    f"Jumlah keyword maksimal {FAQ_KEYWORD_MAX_TERMS} term."
                )
            elif any(len(term) > FAQ_KEYWORD_MAX_TERM_LENGTH for term in terms):
                errors["keywords"] = (
                    f"Setiap term keyword maksimal {FAQ_KEYWORD_MAX_TERM_LENGTH} karakter."
                )
            elif terms:
                joined = ", ".join(terms)
                if len(joined) > FAQ_KEYWORDS_MAX_LENGTH:
                    errors["keywords"] = (
                        f"Keyword maksimal {FAQ_KEYWORDS_MAX_LENGTH} karakter."
                    )
                else:
                    normalized_keywords = joined

    sort_order = 0
    if sort_order_raw:
        if not re.fullmatch(r"\d+", sort_order_raw):
            errors["sort_order"] = "Urutan harus berupa bilangan bulat non-negatif."
        else:
            sort_order = int(sort_order_raw)
            if sort_order > 10_000:
                errors["sort_order"] = "Urutan maksimal bernilai 10000."

    if isinstance(is_active_raw, bool):
        is_active = is_active_raw
    elif is_active_raw is None:
        is_active = False
    else:
        is_active = str(is_active_raw).strip().lower() in {"1", "true", "on", "yes", "ya"}

    if errors:
        raise FAQValidationError(errors)

    return {
        "category_id": category_id,
        "question": question,
        "answer": answer,
        "keywords": normalized_keywords,
        "sort_order": sort_order,
        "is_active": is_active,
    }


def create_faq(data: Mapping[str, Any], *, actor_user_id: int | None) -> FAQ:
    """Simpan entri FAQ baru."""
    faq = FAQ(
        category_id=data["category_id"],
        question=data["question"],
        answer=data["answer"],
        keywords=data["keywords"],
        sort_order=data["sort_order"],
        is_active=data["is_active"],
        created_by_id=actor_user_id,
        updated_by_id=actor_user_id,
    )
    db.session.add(faq)
    db.session.commit()
    return faq


def update_faq(
    faq: FAQ, data: Mapping[str, Any], *, actor_user_id: int | None
) -> FAQ:
    """Perbarui konten dan status FAQ yang sudah ada."""
    faq.category_id = data["category_id"]
    faq.question = data["question"]
    faq.answer = data["answer"]
    faq.keywords = data["keywords"]
    faq.sort_order = data["sort_order"]
    faq.is_active = data["is_active"]
    faq.updated_by_id = actor_user_id
    db.session.commit()
    return faq


def set_faq_active(
    faq: FAQ, *, is_active: bool, actor_user_id: int | None
) -> FAQ:
    """Aktifkan atau nonaktifkan FAQ (soft delete, menjaga integritas ChatLog)."""
    faq.is_active = bool(is_active)
    faq.updated_by_id = actor_user_id
    db.session.commit()
    return faq


def get_faq_by_id(faq_id: int) -> FAQ | None:
    """Ambil satu FAQ beserta relasi kategori dan pembuatnya."""
    return db.session.scalar(
        select(FAQ)
        .options(
            joinedload(FAQ.category),
            joinedload(FAQ.created_by),
            joinedload(FAQ.updated_by),
        )
        .where(FAQ.id == faq_id)
    )


def get_active_faqs(
    category_id: int | None = None, *, limit: int | None = None
) -> list[FAQ]:
    """Ambil daftar FAQ aktif (dapat difilter per kategori K1-K7)."""
    stmt = (
        select(FAQ)
        .join(FAQ.category)
        .options(joinedload(FAQ.category))
        .where(FAQ.is_active.is_(True), Category.is_active.is_(True))
        .order_by(FAQ.sort_order.asc(), FAQ.id.asc())
    )
    if category_id is not None:
        stmt = stmt.where(FAQ.category_id == category_id)
    if limit is not None:
        stmt = stmt.limit(max(1, limit))
    return list(db.session.scalars(stmt).all())


def parse_admin_faq_filters(
    raw_params: Mapping[str, str | None], categories: Sequence[Category]
) -> tuple[dict[str, Any] | None, dict[str, str]]:
    """Validasi parameter filter daftar FAQ Admin Sarpras."""
    errors: dict[str, str] = {}
    validated: dict[str, Any] = {}

    valid_category_ids = {c.id for c in categories}
    raw_cat = (raw_params.get("category_id") or "").strip()
    if not raw_cat or raw_cat.lower() in {"all", "semua"}:
        validated["category_id"] = None
    elif not raw_cat.isdigit() or int(raw_cat) not in valid_category_ids:
        errors["category_id"] = "Filter kategori tidak valid."
    else:
        validated["category_id"] = int(raw_cat)

    raw_status = (raw_params.get("status") or "").strip().lower()
    if not raw_status or raw_status in {"all", "semua"}:
        validated["status"] = None
    elif raw_status in {"active", "inactive"}:
        validated["status"] = raw_status
    else:
        errors["status"] = "Filter status FAQ harus aktif, nonaktif, atau semua."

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
        errors["per_page"] = "Jumlah item per halaman harus antara 1 sampai 50."
    else:
        per_page_val = int(raw_per_page)
        if per_page_val < 1 or per_page_val > 50:
            errors["per_page"] = "Jumlah item per halaman harus antara 1 sampai 50."
        else:
            validated["per_page"] = per_page_val

    if errors:
        return None, errors
    return validated, {}


def build_ilike_pattern(keyword: str) -> str:
    """Bangun pola ILIKE substring yang aman terhadap wildcard % dan _."""
    escaped = (
        keyword.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )
    return f"%{escaped}%"


def get_admin_faqs_paginated(filters: Mapping[str, Any]) -> Pagination:
    """Ambil daftar FAQ terpaginasi untuk panel Admin Sarpras."""
    stmt = (
        select(FAQ)
        .join(FAQ.category)
        .options(joinedload(FAQ.category), joinedload(FAQ.updated_by))
        .order_by(Category.code.asc(), FAQ.sort_order.asc(), FAQ.id.asc())
    )
    if filters.get("category_id") is not None:
        stmt = stmt.where(FAQ.category_id == filters["category_id"])
    if filters.get("status") == "active":
        stmt = stmt.where(FAQ.is_active.is_(True))
    elif filters.get("status") == "inactive":
        stmt = stmt.where(FAQ.is_active.is_(False))
    if filters.get("keyword"):
        pattern = build_ilike_pattern(filters["keyword"])
        stmt = stmt.where(
            or_(
                FAQ.question.ilike(pattern, escape="\\"),
                FAQ.answer.ilike(pattern, escape="\\"),
                FAQ.keywords.ilike(pattern, escape="\\"),
            )
        )
    return db.paginate(
        stmt,
        page=filters.get("page", 1),
        per_page=filters.get("per_page", 20),
        error_out=False,
    )


def _count_exact_keyword_hits(normalized_query: str, faq: FAQ) -> int:
    if not normalized_query or not faq.keywords:
        return 0
    hits = 0
    for term in parse_keywords(faq.keywords):
        phrase = _normalize_text(term)
        if not phrase:
            continue
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", normalized_query):
            hits += 1
    return hits


def match_faq_from_list(
    query: str,
    faqs: Sequence[FAQ],
    *,
    threshold: float = FAQ_SCORE_THRESHOLD,
    min_tokens: int = FAQ_MIN_CONTENT_TOKENS,
    ambiguity_margin: float = FAQ_AMBIGUITY_MARGIN,
) -> FAQMatchResult | None:
    """
    Cocokkan pertanyaan ke daftar FAQ aktif secara deterministik (TSK-TBD-10).

    Aturan:
    1. Exact keyword phrase (batas kata) langsung menang; tie-break keyword hit,
       sort_order, lalu id.
    2. Jika tidak ada exact phrase match, wajib minimal ``min_tokens`` token konten
       pada pertanyaan yang cocok dengan token pertanyaan+keyword FAQ dan skor
       >= ``threshold`` (0.60).
    3. Jika selisih skor top-1 dan top-2 < ``ambiguity_margin`` (0.10), dianggap
       ambigu dan mengembalikan None agar memakai fallback Gemini.
    """
    if not query or not faqs:
        return None

    normalized_query = _normalize_text(query)
    if not normalized_query:
        return None

    # 1. Prioritas exact keyword phrase
    exact_candidates: list[tuple[int, int, int, FAQ]] = []
    for faq in faqs:
        hits = _count_exact_keyword_hits(normalized_query, faq)
        if hits > 0:
            exact_candidates.append((-hits, faq.sort_order, faq.id, faq))
    if exact_candidates:
        exact_candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        winner = exact_candidates[0][3]
        return FAQMatchResult(faq=winner, score=1.0, match_type="exact_keyword")

    # 2. Keyword/token overlap
    query_tokens = tokenize_content(query)
    if len(query_tokens) < min_tokens:
        return None

    overlap_candidates: list[tuple[float, int, int, int, FAQ]] = []
    for faq in faqs:
        keyword_terms = parse_keywords(faq.keywords)
        faq_tokens = tokenize_content(faq.question)
        keyword_hit_count = 0
        for term in keyword_terms:
            term_tokens = tokenize_content(term)
            faq_tokens.update(term_tokens)
            if term_tokens and term_tokens.issubset(query_tokens):
                keyword_hit_count += 1

        matched = query_tokens & faq_tokens
        if len(matched) < min_tokens:
            continue

        score = len(matched) / len(query_tokens)
        if score >= threshold:
            overlap_candidates.append(
                (-score, -keyword_hit_count, faq.sort_order, faq.id, faq)
            )

    if not overlap_candidates:
        return None

    overlap_candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    top1_score = -overlap_candidates[0][0]
    if len(overlap_candidates) > 1:
        top2_score = -overlap_candidates[1][0]
        if (top1_score - top2_score) < ambiguity_margin:
            return None

    return FAQMatchResult(
        faq=overlap_candidates[0][4],
        score=round(top1_score, 4),
        match_type="overlap",
    )


def find_best_faq_match(
    query: str, *, category_id: int | None = None
) -> FAQMatchResult | None:
    """Cari FAQ terbaik dari database sesuai kategori terpilih (bila ada)."""
    faqs = get_active_faqs(category_id=category_id)
    return match_faq_from_list(query, faqs)


def get_faq_context_for_prompt(
    query: str,
    *,
    category_id: int | None = None,
    limit: int = FAQ_PROMPT_CONTEXT_LIMIT,
) -> list[FAQ]:
    """Ambil maksimal ``limit`` FAQ aktif terdekat sebagai referensi data Gemini."""
    if limit < 1:
        return []
    faqs = get_active_faqs(
        category_id=category_id, limit=FAQ_CONTEXT_CANDIDATE_LIMIT
    )
    if not faqs:
        return []

    query_tokens = tokenize_content(query)
    scored: list[tuple[int, int, int, FAQ]] = []
    for faq in faqs:
        faq_tokens = tokenize_content(faq.question) | tokenize_content(faq.keywords or "")
        overlap = len(query_tokens & faq_tokens) if query_tokens else 0
        scored.append((-overlap, faq.sort_order, faq.id, faq))
    scored.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in scored[:limit]]
