"""Rute Hybrid AI Chatbot: FAQ-first, Gemini fallback, dan Riwayat Pelapor (FR-11, FR-13)."""
from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    has_app_context,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from app.services.chat_log_service import (
    MAX_PAGE,
    get_reporter_chat_logs_paginated,
    record_chat_log,
    truncate_answer_for_storage,
)
from app.services.chatbot_service import (
    MAX_MESSAGE_LENGTH,
    SAFE_FALLBACK_MESSAGE,
    ChatbotError,
    ask_gemini,
)
from app.services.faq_service import (
    FAQ_PROMPT_CONTEXT_LIMIT,
    find_best_faq_match,
    get_active_faqs,
    get_faq_context_for_prompt,
)
from app.services.ticket_report import get_active_categories
from app.utils.rate_limiter import SlidingWindowRateLimiter, get_client_ip

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")


class _ChatbotMinuteLimiter(SlidingWindowRateLimiter):
    def _resolve_limits(self) -> tuple[int, int]:
        if has_app_context():
            return (
                int(current_app.config.get("CHATBOT_MAX_REQUESTS_PER_MINUTE", 10)),
                60,
            )
        return self.limit, self.window_seconds


class _ChatbotDailyLimiter(SlidingWindowRateLimiter):
    def _resolve_limits(self) -> tuple[int, int]:
        if has_app_context():
            return (
                int(current_app.config.get("CHATBOT_MAX_REQUESTS_PER_DAY", 300)),
                86400,
            )
        return self.limit, self.window_seconds


# Batas 10 pesan/menit/IP dan kuota 300 panggilan Gemini/hari.
chatbot_limiter = _ChatbotMinuteLimiter(limit=10, window_seconds=60)
chatbot_daily_limiter = _ChatbotDailyLimiter(limit=300, window_seconds=86400)


def _error(message: str, status: int):
    response = jsonify(error=message)
    response.headers["Cache-Control"] = "no-store"
    return response, status


def _reject_staff_json():
    if getattr(g, "current_user", None) is not None:
        return _error("Fitur chatbot hanya tersedia untuk pelapor dan publik.", 403)
    return None


@chatbot_bp.get("/faq")
def list_public_faqs():
    """Kembalikan kategori aktif K1-K7 dan daftar FAQ aktif untuk chip UI."""
    staff_guard = _reject_staff_json()
    if staff_guard is not None:
        return staff_guard

    categories = get_active_categories()
    category_map = {cat.id: cat for cat in categories}

    raw_category_id = (request.args.get("category_id") or "").strip()
    category_id: int | None = None
    if raw_category_id:
        if not raw_category_id.isdigit() or int(raw_category_id) not in category_map:
            return _error("Kategori tidak valid.", 400)
        category_id = int(raw_category_id)

    faqs = get_active_faqs(category_id=category_id)
    response = jsonify(
        categories=[
            {"id": cat.id, "code": cat.code, "name": cat.name}
            for cat in categories
        ],
        faqs=[
            {
                "id": item.id,
                "category_id": item.category_id,
                "category_code": item.category.code if item.category else None,
                "question": item.question,
            }
            for item in faqs
        ],
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@chatbot_bp.post("/pesan")
def send_message():
    """Proses pesan chatbot: FAQ-first, Gemini fallback, dan fallback aman."""
    staff_guard = _reject_staff_json()
    if staff_guard is not None:
        return staff_guard

    max_body = int(current_app.config.get("CHATBOT_MAX_BODY_BYTES", 16 * 1024))
    if request.content_length is not None and request.content_length > max_body:
        return _error("Ukuran permintaan melebihi batas maksimal 16 KB.", 413)
    raw_body = request.get_data(cache=True)
    if len(raw_body) > max_body:
        return _error("Ukuran permintaan melebihi batas maksimal 16 KB.", 413)

    allowed, retry_after = chatbot_limiter.hit(get_client_ip(request))
    if not allowed:
        response, status = _error(
            f"Terlalu banyak pesan. Coba lagi dalam {retry_after} detik.", 429
        )
        response.headers["Retry-After"] = str(retry_after)
        return response, status

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("Format permintaan tidak valid.", 400)

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return _error("Pesan wajib diisi.", 400)
    message = message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        return _error(f"Pesan maksimal {MAX_MESSAGE_LENGTH} karakter.", 400)

    categories = get_active_categories()
    category_map = {cat.id: cat for cat in categories}
    raw_category_id = payload.get("category_id")
    selected_category = None
    category_id: int | None = None
    if raw_category_id not in (None, ""):
        if isinstance(raw_category_id, bool) or not str(raw_category_id).strip().isdigit():
            return _error("Kategori tidak valid.", 400)
        candidate_id = int(str(raw_category_id).strip())
        if candidate_id not in category_map:
            return _error("Kategori tidak valid.", 400)
        category_id = candidate_id
        selected_category = category_map[candidate_id]

    # 1. FAQ-first (deterministik, tanpa panggilan jaringan)
    match = find_best_faq_match(message, category_id=category_id)
    faq_id: int | None = None
    resolved_category_id: int | None = category_id

    if match is not None:
        reply = match.faq.answer
        source = "faq"
        faq_id = match.faq.id
        resolved_category_id = match.faq.category_id
    else:
        # 2. Gemini fallback jika tersedia API key dan kuota harian mencukupi
        api_key = (current_app.config.get("GEMINI_API_KEY") or "").strip()
        if api_key:
            daily_allowed, _ = chatbot_daily_limiter.hit("gemini:daily")
            if daily_allowed:
                faq_context = get_faq_context_for_prompt(
                    message,
                    category_id=category_id,
                    limit=FAQ_PROMPT_CONTEXT_LIMIT,
                )
                try:
                    raw_reply = ask_gemini(
                        message,
                        payload.get("history"),
                        api_key=api_key,
                        model=current_app.config["GEMINI_MODEL"],
                        timeout=current_app.config["GEMINI_TIMEOUT_SECONDS"],
                        category=selected_category,
                        faq_context=faq_context,
                    )
                    reply = truncate_answer_for_storage(raw_reply)
                    source = "ai"
                except ChatbotError:
                    reply = SAFE_FALLBACK_MESSAGE
                    source = "fallback"
            else:
                reply = SAFE_FALLBACK_MESSAGE
                source = "fallback"
        else:
            # 3. Fallback aman tanpa API key
            reply = SAFE_FALLBACK_MESSAGE
            source = "fallback"

    # Simpan Chat Log HANYA jika Pelapor terautentikasi; anonim tidak disimpan.
    reporter = getattr(g, "reporter", None)
    reporter_id = reporter.id if reporter is not None else None
    record_chat_log(
        reporter_id=reporter_id,
        category_id=resolved_category_id,
        faq_id=faq_id,
        question=message,
        answer=reply,
        source=source,
    )

    response = jsonify(
        reply=reply,
        source=source,
        category_id=resolved_category_id,
        faq_id=faq_id,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@chatbot_bp.get("/riwayat")
def reporter_chat_history():
    """Tampilkan riwayat Chat Log milik Pelapor terautentikasi (maks 90 hari)."""
    if getattr(g, "current_user", None) is not None:
        abort(403)
    if getattr(g, "reporter", None) is None:
        return redirect(url_for("auth.reporter_login"))

    raw_page = (request.args.get("page") or "1").strip()
    if (
        raw_page.isascii()
        and raw_page.isdigit()
        and len(raw_page) <= len(str(MAX_PAGE))
    ):
        page = int(raw_page)
        if page < 1 or page > MAX_PAGE:
            page = 1
    else:
        page = 1
    pagination = get_reporter_chat_logs_paginated(
        reporter_id=g.reporter.id, page=page, per_page=15
    )
    return render_template(
        "reporter/chat_log.html",
        logs=pagination.items,
        pagination=pagination,
    )
