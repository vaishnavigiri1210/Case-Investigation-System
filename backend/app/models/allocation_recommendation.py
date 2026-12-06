from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    Enum,
    Numeric,
    Text,
    DateTime,
    TIMESTAMP,
    text,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects import mysql

from backend.app.database import Base


class AllocationRecommendation(Base):
    __tablename__ = "allocation_recommendations"

    id = Column(
        mysql.BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    allocation_run_id = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey(
            "allocation_runs.id",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        nullable=False,
    )

    task_id = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("tasks.id", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )

    recommended_investigator_id = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )

    compatibility_score = Column(
        Numeric(7, 4),
        nullable=False,
        default=0.0000,
        server_default="0.0000",
    )

    recommendation_reason = Column(Text, nullable=True)

    decision_status = Column(
        Enum(
            "PENDING",
            "APPROVED",
            "REJECTED",
            name="allocation_decision_status",
        ),
        nullable=False,
        default="PENDING",
        server_default="PENDING",
    )

    decided_by = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )

    decided_at = Column(DateTime, nullable=True)

    decision_remarks = Column(Text, nullable=True)

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint(
            "allocation_run_id",
            "task_id",
            name="uq_allocation_run_task",
        ),
        Index("idx_recommendation_task", "task_id"),
        Index(
            "idx_recommendation_investigator",
            "recommended_investigator_id",
        ),
        Index("idx_recommendation_status", "decision_status"),
    )