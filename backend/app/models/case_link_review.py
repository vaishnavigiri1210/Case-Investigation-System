
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from backend.app.database import Base


class CaseLinkReviewHistory(Base):
    __tablename__ = "case_link_reviews"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    case_link_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "case_links.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    previous_status = Column(
        String(32),
        nullable=True,
    )

    new_status = Column(
        String(32),
        nullable=False,
    )

    review_remarks = Column(
        Text,
        nullable=True,
    )

    reviewed_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    reviewed_at = Column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    case_link = relationship(
        "CaseLink",
        back_populates="review_history",
    )

    reviewer = relationship(
        "User",
        foreign_keys=[reviewed_by],
    )
