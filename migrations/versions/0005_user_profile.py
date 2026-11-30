"""add Pelapor NIM and profile fields

Revision ID: 0005_user_profile
Revises: 0004_hybrid_chatbot
Create Date: 2026-11-30

Kolom nullable agar akun lama tetap valid.
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_user_profile"
down_revision = "0004_hybrid_chatbot"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("nim", sa.String(length=10), nullable=True))
    op.add_column(
        "users", sa.Column("program_study", sa.String(length=3), nullable=True)
    )
    op.add_column(
        "users", sa.Column("class_year", sa.SmallInteger(), nullable=True)
    )
    op.add_column(
        "users", sa.Column("email", sa.String(length=254), nullable=True)
    )
    op.create_unique_constraint("uq_users_nim", "users", ["nim"])
    op.create_index(
        "uq_users_email_lower",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )


def downgrade():
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_constraint("uq_users_nim", "users", type_="unique")
    op.drop_column("users", "email")
    op.drop_column("users", "class_year")
    op.drop_column("users", "program_study")
    op.drop_column("users", "nim")
