"""Model FAQ Hybrid AI Chatbot per kategori (FR-12)."""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

FAQ_QUESTION_MAX_LENGTH = 200
FAQ_ANSWER_MAX_LENGTH = 1000
FAQ_KEYWORDS_MAX_LENGTH = 500
FAQ_KEYWORD_MAX_TERMS = 20
FAQ_KEYWORD_MAX_TERM_LENGTH = 40

FAQ_QUESTION_LENGTH_CHECK_SQL = "char_length(question) BETWEEN 1 AND 200"
FAQ_ANSWER_LENGTH_CHECK_SQL = "char_length(answer) BETWEEN 1 AND 1000"
FAQ_KEYWORDS_LENGTH_CHECK_SQL = (
    "keywords IS NULL OR char_length(keywords) <= 500"
)


class FAQ(Base):
    __tablename__ = "faqs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )

    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    category: Mapped["Category"] = relationship(
        "Category", foreign_keys=[category_id]
    )
    created_by: Mapped["User | None"] = relationship(
        "User", foreign_keys=[created_by_id]
    )
    updated_by: Mapped["User | None"] = relationship(
        "User", foreign_keys=[updated_by_id]
    )

    __table_args__ = (
        CheckConstraint(
            FAQ_QUESTION_LENGTH_CHECK_SQL, name="ck_faqs_question_length"
        ),
        CheckConstraint(
            FAQ_ANSWER_LENGTH_CHECK_SQL, name="ck_faqs_answer_length"
        ),
        CheckConstraint(
            FAQ_KEYWORDS_LENGTH_CHECK_SQL, name="ck_faqs_keywords_length"
        ),
        Index(
            "ix_faqs_category_id_is_active_sort_order",
            "category_id",
            "is_active",
            "sort_order",
        ),
    )

    def __repr__(self) -> str:  # pragma: no cover - representation only
        return f"<FAQ id={self.id} category_id={self.category_id}>"


from app.models.category import Category  # noqa: E402,F401
from app.models.user import User  # noqa: E402,F401
