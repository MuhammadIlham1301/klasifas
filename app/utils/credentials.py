"""Validasi kredensial bersama untuk registrasi web dan CLI."""
import re

USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]{3,64}$")
NIM_PATTERN = re.compile(r"^\d{10}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
FULL_NAME_MAX_LENGTH = 120
CLASS_YEAR_MIN = 2000
CLASS_YEAR_MAX = 2026
PROGRAM_STUDY_OPTIONS = (
    ("STI", "STI"),
    ("TI", "Teknik Informatika"),
    ("TM", "Teknik Mesin"),
    ("TE", "Teknik Elektro"),
    ("TRM", "Teknologi Rekayasa Mekatronika"),
)
PROGRAM_STUDY_CODES = frozenset(code for code, _ in PROGRAM_STUDY_OPTIONS)


def normalize_username(username: str) -> str:
    return (username or "").strip().lower()


def username_validation_error(username: str) -> str | None:
    if not USERNAME_PATTERN.fullmatch(normalize_username(username)):
        return (
            "Username tidak valid. Gunakan 3-64 karakter: huruf kecil, angka, "
            "titik, garis bawah, atau tanda hubung."
        )
    return None


def nim_validation_error(nim: str) -> str | None:
    if not NIM_PATTERN.fullmatch((nim or "").strip()):
        return "NIM wajib 10 digit angka."
    return None


def program_study_validation_error(program_study: str) -> str | None:
    if (program_study or "").strip() not in PROGRAM_STUDY_CODES:
        return "Program studi tidak valid."
    return None


def class_year_validation_error(class_year: str) -> str | None:
    value = (class_year or "").strip()
    if not re.fullmatch(r"\d{4}", value):
        return "Angkatan wajib 4 digit tahun."
    if not CLASS_YEAR_MIN <= int(value) <= CLASS_YEAR_MAX:
        return f"Angkatan harus antara {CLASS_YEAR_MIN} sampai {CLASS_YEAR_MAX}."
    return None


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def email_validation_error(email: str) -> str | None:
    normalized = normalize_email(email)
    if not normalized:
        return "Email wajib diisi."
    if len(normalized) > 254 or not EMAIL_PATTERN.fullmatch(normalized):
        return "Format email tidak valid."
    return None


def password_validation_error(password: str, username: str) -> str | None:
    length = len(password or "")
    if length < MIN_PASSWORD_LENGTH:
        return f"Password minimal {MIN_PASSWORD_LENGTH} karakter."
    if length > MAX_PASSWORD_LENGTH:
        return f"Password maksimal {MAX_PASSWORD_LENGTH} karakter."
    if password.strip().lower() == normalize_username(username):
        return "Password tidak boleh sama dengan username atau NIM."
    return None


def full_name_validation_error(full_name: str) -> str | None:
    cleaned = (full_name or "").strip()
    if not cleaned:
        return "Nama lengkap wajib diisi."
    if len(cleaned) > FULL_NAME_MAX_LENGTH:
        return f"Nama lengkap maksimal {FULL_NAME_MAX_LENGTH} karakter."
    return None
