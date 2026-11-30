"""Model Chat Log Hybrid AI Chatbot (FR-13)."""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    desc,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

CHAT_LOG_QUESTION_MAX_LENGTH = 1000
CHAT_LOG_ANSWER_MAX_LENGTH = 2000
CHAT_LOG_SOURCES = ("faq", "ai", "fallback")

CHAT_LOG_QUESTION_LENGTH_CHECK_SQL = "char_length(question) BETWEEN 1 AND 1000"
CHAT_LOG_ANSWER_LENGTH_CHECK_SQL = "char_length(answer) BETWEEN 1 AND 2000"
CHAT_LOG_SOURCE_CHECK_SQL = "source IN ('faq', 'ai', 'fallback')"


class ChatLog(Base):
    __tablename__ = "chat_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    reporter_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True
    )
    faq_id: Mapped[int | None] = mapped_column(
        ForeignKey("faqs.id", ondelete="SET NULL"), nullable=True
    )

    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    reporter: Mapped["User | None"] = relationship(
        "User", foreign_keys=[reporter_id]
    )
    category: Mapped["Category | None"] = relationship(
        "Category", foreign_keys=[category_id]
    )
    faq: Mapped["FAQ | None"] = relationship("FAQ", foreign_keys=[faq_id])

    __table_args__ = (
        CheckConstraint(
            CHAT_LOG_QUESTION_LENGTH_CHECK_SQL,
            name="ck_chat_logs_question_length",
        ),
        CheckConstraint(
            CHAT_LOG_ANSWER_LENGTH_CHECK_SQL,
            name="ck_chat_logs_answer_length",
        ),
        CheckConstraint(CHAT_LOG_SOURCE_CHECK_SQL, name="ck_chat_logs_source"),
        Index(
            "ix_chat_logs_reporter_id_created_at",
            "reporter_id",
            desc("created_at"),
        ),
        Index("ix_chat_logs_created_at", desc("created_at")),
        Index("ix_chat_logs_category_id", "category_id"),
    )

    def __repr__(self) -> str:  # pragma: no cover - representation only
        return f"<ChatLog id={self.id} source={self.source}>"


from app.models.category import Category  # noqa: E402,F401
from app.models.faq import FAQ  # noqa: E402,F401
from app.models.user import User  # noqa: E402,F401
