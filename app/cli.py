"""Perintah CLI lokal untuk provisioning akun staf dan pelapor (SECURITY.md §4.4).

Password selalu dimasukkan lewat prompt tersembunyi; password maupun hash
tidak pernah dicetak.
"""
import click
from datetime import datetime, timezone
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.user import User
from app.services.legacy_revision import (
    ADOPTED,
    LegacyAdoptError,
    adopt_legacy_0003,
)
from app.services.chat_log_service import (
    CHAT_LOG_RETENTION_DAYS,
    DEFAULT_PURGE_BATCH_SIZE,
    MAX_PURGE_BATCH_SIZE,
    MIN_PURGE_BATCH_SIZE,
    purge_expired_chat_logs,
)
from app.utils.credentials import (
    FULL_NAME_MAX_LENGTH,
    MIN_PASSWORD_LENGTH,
    USERNAME_PATTERN,
    full_name_validation_error,
    normalize_username,
    password_validation_error,
    username_validation_error,
)
from app.utils.decorators import REPORTER_ROLE, STAFF_ROLES
from app.utils.password import hash_password


def validate_username(username: str) -> str:
    """Normalisasi dan validasi username; lempar ClickException bila tidak valid."""
    normalized = normalize_username(username)
    error = username_validation_error(normalized)
    if error:
        raise click.ClickException(error)
    return normalized


def validate_password(password: str, username: str) -> str:
    """Validasi kebijakan password minimal; tolak password yang menyamai username."""
    error = password_validation_error(password, username)
    if error:
        raise click.ClickException(error)
    return password


def _create_account(
    username: str,
    role: str,
    full_name: str,
    label: str,
    allowed_roles: frozenset[str],
) -> None:
    """Validasi input dan buat satu akun dengan password ter-hash."""
    cleaned_username = validate_username(username)

    full_name_error = full_name_validation_error(full_name)
    if full_name_error:
        raise click.ClickException(full_name_error)
    cleaned_full_name = (full_name or "").strip()

    if role not in allowed_roles:
        raise click.ClickException(
            f"Role tidak valid untuk akun {label}: "
            + ", ".join(sorted(allowed_roles))
        )

    existing_id = db.session.scalar(
        select(User.id).where(
            or_(
                User.username == cleaned_username,
                User.nim == cleaned_username,
            )
        )
    )
    if existing_id is not None:
        raise click.ClickException(f"Username '{cleaned_username}' sudah dipakai.")

    password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
    validate_password(password, cleaned_username)

    user = User(
        username=cleaned_username,
        full_name=cleaned_full_name,
        role=role,
        password_hash=hash_password(password),
        is_active=True,
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise click.ClickException(f"Username '{cleaned_username}' sudah dipakai.")

    click.echo(f"Akun {label} dibuat: {cleaned_username} (role={role})")


@click.command("create-staff")
@click.option("--username", prompt=True, help="Username staf (huruf kecil, 3-64 karakter).")
@click.option(
    "--role",
    prompt=True,
    type=click.Choice(sorted(STAFF_ROLES)),
    help="Peran staf yang diberikan.",
)
@click.option("--full-name", prompt="Nama lengkap", help="Nama lengkap staf.")
def create_staff(username: str, role: str, full_name: str) -> None:
    """Buat satu akun staf internal (admin_sarpras, teknisi, atau pimpinan)."""
    _create_account(username, role, full_name, "staf", STAFF_ROLES)


@click.command("create-reporter")
@click.option("--username", prompt=True, help="Username pelapor (huruf kecil, 3-64 karakter).")
@click.option("--full-name", prompt="Nama lengkap", help="Nama lengkap pelapor.")
def create_reporter(username: str, full_name: str) -> None:
    """Buat satu akun pelapor tanpa membuka registrasi publik."""
    _create_account(
        username,
        REPORTER_ROLE,
        full_name,
        "pelapor",
        frozenset({REPORTER_ROLE}),
    )


@click.command("purge-chat-logs")
@click.option(
    "--batch-size",
    default=DEFAULT_PURGE_BATCH_SIZE,
    type=int,
    show_default=True,
    help="Jumlah baris maksimum per batch penghapusan (1-1000).",
)
@click.option(
    "--retention-days",
    default=CHAT_LOG_RETENTION_DAYS,
    type=int,
    show_default=True,
    help="Masa retensi maksimum dalam hari.",
)
@click.option(
    "--now",
    "now",
    type=click.DateTime(),
    default=None,
    help=(
        "Waktu acuan UTC (format 2026-01-31 atau 2026-01-31T08:15:00) untuk "
        "pengujian/backfill. Default: waktu server saat ini."
    ),
)
def purge_chat_logs(batch_size: int, retention_days: int, now) -> None:
    """Hapus fisik Chat Log yang melewati masa retensi 90 hari secara bertahap."""
    if batch_size < MIN_PURGE_BATCH_SIZE or batch_size > MAX_PURGE_BATCH_SIZE:
        raise click.ClickException(
            f"Batch size harus antara {MIN_PURGE_BATCH_SIZE} sampai {MAX_PURGE_BATCH_SIZE}."
        )
    if retention_days < 1 or retention_days > CHAT_LOG_RETENTION_DAYS:
        raise click.ClickException(
            f"Retention days harus antara 1 sampai {CHAT_LOG_RETENTION_DAYS} hari."
        )

    now_utc = None
    if now is not None:
        now_utc = (
            now.replace(tzinfo=timezone.utc)
            if now.tzinfo is None
            else now.astimezone(timezone.utc)
        )
        if now_utc > datetime.now(timezone.utc):
            raise click.ClickException("Waktu acuan '--now' tidak boleh di masa depan.")

    summary = purge_expired_chat_logs(
        batch_size=batch_size, retention_days=retention_days, now=now_utc
    )
    click.echo(
        "purge-chat-logs selesai: "
        f"deleted={summary['deleted_count']} "
        f"cutoff={summary['cutoff']} "
        f"batches={summary['batches']} "
        f"duration_ms={summary['duration_ms']}"
    )


@click.command("adopt-legacy-revision")
def adopt_legacy_revision() -> None:
    """Normalkan revision legacy 0003_add_ticket_photo_constraints (sekali jalan).

    Tidak dijalankan otomatis saat startup. Jalankan secara eksplisit sebelum
    `flask db upgrade` pada database yang masih mencatat ID legacy 33 karakter.
    """
    try:
        with db.engine.begin() as connection:
            result = adopt_legacy_0003(connection)
    except LegacyAdoptError as exc:
        raise click.ClickException(str(exc))

    if result == ADOPTED:
        click.echo(
            "adopt-legacy-revision: revision legacy dinormalkan ke "
            "0003_ticket_photo_constraints."
        )
    else:
        click.echo("adopt-legacy-revision: tidak ada revision legacy; no-op.")


def register_cli(app) -> None:
    """Daftarkan perintah CLI KlasiFas pada instance aplikasi Flask."""
    app.cli.add_command(create_staff)
    app.cli.add_command(create_reporter)
    app.cli.add_command(purge_chat_logs)
    app.cli.add_command(adopt_legacy_revision)
