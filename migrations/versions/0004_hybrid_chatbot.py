"""create FAQ and Chat Log tables for the hybrid chatbot

Revision ID: 0004_hybrid_chatbot
Revises: 0003_add_ticket_photo_constraints
Create Date: 2026-11-29

Tabel baru untuk FR-11/FR-12/FR-13. Kategori K1-K7 tidak diubah.
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0004_hybrid_chatbot"
down_revision = "0003_add_ticket_photo_constraints"
branch_labels = None
depends_on = None


FAQ_QUESTION_LENGTH_CHECK_SQL = "char_length(question) BETWEEN 1 AND 200"
FAQ_ANSWER_LENGTH_CHECK_SQL = "char_length(answer) BETWEEN 1 AND 1000"
FAQ_KEYWORDS_LENGTH_CHECK_SQL = (
    "keywords IS NULL OR char_length(keywords) <= 500"
)

CHAT_LOG_QUESTION_LENGTH_CHECK_SQL = "char_length(question) BETWEEN 1 AND 1000"
CHAT_LOG_ANSWER_LENGTH_CHECK_SQL = "char_length(answer) BETWEEN 1 AND 2000"
CHAT_LOG_SOURCE_CHECK_SQL = "source IN ('faq', 'ai', 'fallback')"


def upgrade():
    op.create_table(
        "faqs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("keywords", sa.Text(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("created_by_id", sa.BigInteger(), nullable=True),
        sa.Column("updated_by_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            FAQ_QUESTION_LENGTH_CHECK_SQL, name="ck_faqs_question_length"
        ),
        sa.CheckConstraint(
            FAQ_ANSWER_LENGTH_CHECK_SQL, name="ck_faqs_answer_length"
        ),
        sa.CheckConstraint(
            FAQ_KEYWORDS_LENGTH_CHECK_SQL, name="ck_faqs_keywords_length"
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_faqs_category_id_categories",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name="fk_faqs_created_by_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name="fk_faqs_updated_by_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_faqs"),
    )
    op.create_index(
        "ix_faqs_category_id_is_active_sort_order",
        "faqs",
        ["category_id", "is_active", "sort_order"],
    )

    op.create_table(
        "chat_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("reporter_id", sa.BigInteger(), nullable=True),
        sa.Column("category_id", sa.BigInteger(), nullable=True),
        sa.Column("faq_id", sa.BigInteger(), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            CHAT_LOG_QUESTION_LENGTH_CHECK_SQL,
            name="ck_chat_logs_question_length",
        ),
        sa.CheckConstraint(
            CHAT_LOG_ANSWER_LENGTH_CHECK_SQL,
            name="ck_chat_logs_answer_length",
        ),
        sa.CheckConstraint(
            CHAT_LOG_SOURCE_CHECK_SQL, name="ck_chat_logs_source"
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name="fk_chat_logs_reporter_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_chat_logs_category_id_categories",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["faq_id"],
            ["faqs.id"],
            name="fk_chat_logs_faq_id_faqs",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_logs"),
    )
    op.create_index(
        "ix_chat_logs_reporter_id_created_at",
        "chat_logs",
        ["reporter_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_chat_logs_created_at",
        "chat_logs",
        [sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_chat_logs_category_id",
        "chat_logs",
        ["category_id"],
    )


def downgrade():
    op.drop_index("ix_chat_logs_category_id", table_name="chat_logs")
    op.drop_index("ix_chat_logs_created_at", table_name="chat_logs")
    op.drop_index(
        "ix_chat_logs_reporter_id_created_at", table_name="chat_logs"
    )
    op.drop_table("chat_logs")

    op.drop_index(
        "ix_faqs_category_id_is_active_sort_order", table_name="faqs"
    )
    op.drop_table("faqs")
