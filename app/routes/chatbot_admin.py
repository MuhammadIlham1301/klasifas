"""Rute Admin Sarpras untuk mengelola FAQ (FR-12) dan membaca Chat Log (FR-13)."""
from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from app.services.chat_log_service import (
    format_reporter_detail_label,
    format_reporter_list_label,
    get_admin_chat_log_by_id,
    get_admin_chat_logs_paginated,
    parse_admin_chat_log_filters,
)
from app.services.faq_service import (
    FAQValidationError,
    create_faq,
    get_admin_faqs_paginated,
    get_faq_by_id,
    parse_admin_faq_filters,
    set_faq_active,
    update_faq,
    validate_faq_input,
)
from app.services.ticket_report import get_active_categories
from app.utils.decorators import role_required

chatbot_admin_bp = Blueprint(
    "chatbot_admin", __name__, url_prefix="/admin/chatbot"
)


@chatbot_admin_bp.get("/faq")
@role_required("admin_sarpras")
def faq_list():
    """Daftar FAQ per kategori K1-K7 dengan filter dan paginasi untuk Admin Sarpras."""
    categories = get_active_categories()
    raw_params = {
        "category_id": request.args.get("category_id"),
        "status": request.args.get("status"),
        "keyword": request.args.get("keyword"),
        "page": request.args.get("page"),
        "per_page": request.args.get("per_page"),
    }
    validated, errors = parse_admin_faq_filters(raw_params, categories)
    form_filters = {
        k: (v.strip() if v is not None else "") for k, v in raw_params.items()
    }

    if errors:
        for msg in errors.values():
            flash(msg, "danger")
        return render_template(
            "admin/faq_list.html",
            faqs=[],
            pagination=None,
            categories=categories,
            active_filters=form_filters,
        )

    pagination = get_admin_faqs_paginated(validated)
    active_filters = {
        "category_id": str(validated["category_id"] or ""),
        "status": validated["status"] or "all",
        "keyword": validated["keyword"] or "",
        "per_page": validated["per_page"],
    }
    return render_template(
        "admin/faq_list.html",
        faqs=pagination.items,
        pagination=pagination,
        categories=categories,
        active_filters=active_filters,
    )


@chatbot_admin_bp.route("/faq/baru", methods=["GET", "POST"])
@role_required("admin_sarpras")
def faq_create():
    """Buat entri FAQ baru pada kategori resmi K1-K7."""
    categories = get_active_categories()
    if request.method == "POST":
        try:
            data = validate_faq_input(request.form, categories)
        except FAQValidationError as exc:
            return (
                render_template(
                    "admin/faq_form.html",
                    faq=None,
                    categories=categories,
                    errors=exc.errors,
                    form_data=request.form,
                    is_edit=False,
                ),
                400,
            )

        create_faq(data, actor_user_id=g.current_user.id)
        flash("FAQ berhasil ditambahkan.", "success")
        return redirect(url_for("chatbot_admin.faq_list"))

    return render_template(
        "admin/faq_form.html",
        faq=None,
        categories=categories,
        errors={},
        form_data={"is_active": "on", "sort_order": "0"},
        is_edit=False,
    )


@chatbot_admin_bp.route("/faq/<int:faq_id>/ubah", methods=["GET", "POST"])
@role_required("admin_sarpras")
def faq_edit(faq_id: int):
    """Ubah konten, urutan, atau status aktif/nonaktif sebuah FAQ."""
    faq = get_faq_by_id(faq_id)
    if faq is None:
        abort(404)

    categories = get_active_categories()
    if request.method == "POST":
        try:
            data = validate_faq_input(
                request.form, categories, faq_id=faq.id
            )
        except FAQValidationError as exc:
            return (
                render_template(
                    "admin/faq_form.html",
                    faq=faq,
                    categories=categories,
                    errors=exc.errors,
                    form_data=request.form,
                    is_edit=True,
                ),
                400,
            )

        update_faq(faq, data, actor_user_id=g.current_user.id)
        flash("FAQ berhasil diperbarui.", "success")
        return redirect(url_for("chatbot_admin.faq_list"))

    form_data = {
        "category_id": str(faq.category_id),
        "question": faq.question,
        "answer": faq.answer,
        "keywords": faq.keywords or "",
        "sort_order": str(faq.sort_order),
        "is_active": "on" if faq.is_active else "",
    }
    return render_template(
        "admin/faq_form.html",
        faq=faq,
        categories=categories,
        errors={},
        form_data=form_data,
        is_edit=True,
    )


@chatbot_admin_bp.post("/faq/<int:faq_id>/status")
@role_required("admin_sarpras")
def faq_set_status(faq_id: int):
    """Set status FAQ secara eksplisit dan idempotent (soft delete)."""
    faq = get_faq_by_id(faq_id)
    if faq is None:
        abort(404)

    raw_is_active = (request.form.get("is_active") or "").strip().lower()
    if raw_is_active not in {"1", "0", "true", "false", "active", "inactive"}:
        abort(400)
    target_active = raw_is_active in {"1", "true", "active"}

    set_faq_active(faq, is_active=target_active, actor_user_id=g.current_user.id)
    flash(
        "FAQ diaktifkan." if target_active else "FAQ dinonaktifkan.",
        "success",
    )
    return redirect(url_for("chatbot_admin.faq_list"))


@chatbot_admin_bp.get("/chat-log")
@role_required("admin_sarpras")
def chat_log_list():
    """Daftar read-only seluruh Chat Log dalam 90 hari untuk Admin Sarpras."""
    categories = get_active_categories()
    raw_params = {
        "category_id": request.args.get("category_id"),
        "source": request.args.get("source"),
        "date_from": request.args.get("date_from"),
        "date_to": request.args.get("date_to"),
        "keyword": request.args.get("keyword"),
        "page": request.args.get("page"),
        "per_page": request.args.get("per_page"),
    }
    validated, errors = parse_admin_chat_log_filters(raw_params, categories)
    form_filters = {
        k: (v.strip() if v is not None else "") for k, v in raw_params.items()
    }

    if errors:
        for msg in errors.values():
            flash(msg, "danger")
        return render_template(
            "admin/chat_log.html",
            logs=[],
            pagination=None,
            categories=categories,
            active_filters=form_filters,
            selected_log=None,
            format_reporter_list_label=format_reporter_list_label,
            format_reporter_detail_label=format_reporter_detail_label,
        )

    pagination = get_admin_chat_logs_paginated(validated)
    active_filters = {
        "category_id": str(validated["category_id"] or ""),
        "source": validated["source"] or "all",
        "date_from": form_filters["date_from"],
        "date_to": form_filters["date_to"],
        "keyword": validated["keyword"] or "",
        "per_page": validated["per_page"],
    }
    return render_template(
        "admin/chat_log.html",
        logs=pagination.items,
        pagination=pagination,
        categories=categories,
        active_filters=active_filters,
        selected_log=None,
        format_reporter_list_label=format_reporter_list_label,
        format_reporter_detail_label=format_reporter_detail_label,
    )


@chatbot_admin_bp.get("/chat-log/<int:log_id>")
@role_required("admin_sarpras")
def chat_log_detail(log_id: int):
    """Detail read-only satu Chat Log dengan identitas full_name + username."""
    log = get_admin_chat_log_by_id(log_id)
    if log is None:
        abort(404)

    return render_template(
        "admin/chat_log.html",
        logs=[],
        pagination=None,
        categories=get_active_categories(),
        active_filters={},
        selected_log=log,
        format_reporter_list_label=format_reporter_list_label,
        format_reporter_detail_label=format_reporter_detail_label,
    )
