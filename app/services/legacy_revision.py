"""Adopsi revision Alembic legacy `0003_add_ticket_photo_constraints`.

Revision lama (33 karakter) tidak muat pada ``alembic_version.version_num``
``varchar(32)``. Perintah ini menormalkannya ke ``0003_ticket_photo_constraints``
(DDL constraint foto sudah diterapkan), hanya bila aman. Tidak dijalankan otomatis
saat startup; harus dipanggil eksplisit via CLI. Revision lain bersifat no-op.
"""
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

LEGACY_REVISION = "0003_add_ticket_photo_constraints"
CANONICAL_REVISION = "0003_ticket_photo_constraints"
PHOTO_CONSTRAINTS = ("ck_tickets_photo_size_bytes", "ck_tickets_photo_mime_type")
VERSION_TABLE = "alembic_version"

# Status hasil adopsi.
ADOPTED = "adopted"
NOOP = "noop"
BLOCKED = "blocked"
UNSAFE = "unsafe"


class LegacyAdoptError(Exception):
    """Kondisi tidak aman untuk menormalkan revision legacy."""


def _current_heads(connection) -> tuple[str, ...]:
    context = MigrationContext.configure(connection)
    return tuple(context.get_current_heads())


def _has_photo_constraints(connection) -> bool:
    inspector = inspect(connection)
    if not inspector.has_table("tickets"):
        return False
    names = {
        c.get("name")
        for c in inspector.get_check_constraints("tickets")
    }
    return all(name in names for name in PHOTO_CONSTRAINTS)


def adopt_legacy_0003(connection) -> str:
    """Normalkan revision legacy bila satu baris dan constraint foto lengkap.

    Mengembalikan salah satu status: ``ADOPTED``, ``NOOP`` (revision lain),
    atau melempar ``LegacyAdoptError`` bila multi-baris/legacy tanpa constraint.
    Tidak melakukan commit; pemanggil mengelola transaksi.
    """
    heads = _current_heads(connection)

    if LEGACY_REVISION not in heads:
        # Tidak ada apa pun untuk diadopsi (termasuk DB baru/kosong).
        return NOOP

    if len(heads) != 1:
        raise LegacyAdoptError(
            "alembic_version berisi lebih dari satu baris; adopsi dibatalkan."
        )

    if not _has_photo_constraints(connection):
        raise LegacyAdoptError(
            "Constraint foto tidak lengkap; DDL 0003 belum diterapkan. "
            "Adopsi dibatalkan agar revision tidak ditandai palsu."
        )

    connection.execute(
        text(
            f"UPDATE {VERSION_TABLE} SET version_num = :canonical "
            "WHERE version_num = :legacy"
        ),
        {"canonical": CANONICAL_REVISION, "legacy": LEGACY_REVISION},
    )
    return ADOPTED
