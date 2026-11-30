"""Jinja filter presentasi waktu untuk KlasiFas.

Timestamp disimpan dalam UTC. Filter ``wib`` mengonversinya ke zona waktu
WIB (Asia/Jakarta) hanya pada lapisan tampilan. Nilai naive dianggap UTC.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")


def to_wib(value):
    """Kembalikan datetime UTC/naive sebagai datetime timezone-aware WIB."""
    if value is None:
        return None
    if not isinstance(value, datetime):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(WIB)


def register_filters(app):
    """Daftarkan filter presentasi pada Jinja environment aplikasi."""
    app.jinja_env.filters["wib"] = to_wib
