
from sqlalchemy import (
    Column,
    DECIMAL,
    DateTime,
    Enum,
    ForeignKey,
    JSON,
    String,
    Text,
    TIMESTAMP,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship

from backend.app.database import Base


class CaseLink(Base):
    __tablename__ = "case_links"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    fir_id_1 = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    fir_id_2 = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    math_score = Column(DECIMAL(7, 4), nullable=True)
    ml_score = Column(DECIMAL(7, 4), nullable=True)
    final_review_score = Column(DECIMAL(7, 4), nullable=True)

    matched_attributes = Column(JSON, nullable=True)
    different_attributes = Column(JSON, nullable=True)
    missing_attributes = Column(JSON, nullable=True)

    # Existing MySQL column is TEXT
    explanation = Column(Text, nullable=True)

    ml_model_version = Column(String(100), nullable=True)

    review_status = Column(
        Enum(
            "PENDING",
            "ACCEPTED",
            "REJECTED",
            "NEEDS_MORE_INFORMATION",
            name="case_link_review_status",
        ),
        nullable=False,
        server_default=text("'PENDING'"),
    )

    reviewed_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    reviewed_at = Column(DateTime, nullable=True)
    review_remarks = Column(Text, nullable=True)

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text(
            "CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        ),
    )

    fir_1 = relationship(
        "FIR",
        foreign_keys=[fir_id_1],
        back_populates="case_links_as_first",
    )

    fir_2 = relationship(
        "FIR",
        foreign_keys=[fir_id_2],
        back_populates="case_links_as_second",
    )

    reviewer = relationship(
        "User",
        foreign_keys=[reviewed_by],
    )

    review_history = relationship(
        "CaseLinkReviewHistory",
        back_populates="case_link",
        cascade="all, delete-orphan",
        order_by="CaseLinkReviewHistory.reviewed_at.desc()",
    )
