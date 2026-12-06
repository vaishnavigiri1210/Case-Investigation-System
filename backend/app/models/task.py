from sqlalchemy import (
    Column, DateTime, Enum, ForeignKey, Numeric,
    String, Text, TIMESTAMP, UniqueConstraint, text
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship

from backend.app.database import Base


class Task(Base):
    __tablename__ = "tasks"

    __table_args__ = (
        UniqueConstraint("generation_key", name="uq_tasks_generation_key"),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    task_title = Column(String(200), nullable=False)
    task_description = Column(Text, nullable=True)

    task_category = Column(
        String(60),
        nullable=False,
        default="GENERAL",
        server_default=text("'GENERAL'"),
    )

    generation_source = Column(
        Enum("AUTO", "MANUAL", name="task_generation_source"),
        nullable=False,
        default="MANUAL",
        server_default=text("'MANUAL'"),
    )

    generation_key = Column(String(191), nullable=True)

    generation_status = Column(
        Enum(
            "PENDING_REVIEW",
            "APPROVED",
            "REJECTED",
            name="task_generation_status",
        ),
        nullable=True,
    )

    required_skill = Column(String(100), nullable=True)

    min_duration_days = Column(Numeric(8, 2), nullable=True)
    estimated_duration_days = Column(Numeric(8, 2), nullable=True)
    max_duration_days = Column(Numeric(8, 2), nullable=True)

    priority_score = Column(
        Numeric(6, 2),
        nullable=False,
        default=0.00,
        server_default=text("0.00"),
    )

    related_fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    related_case_link_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "case_links.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    assigned_station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    assigned_to = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    created_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    priority = Column(
        Enum("LOW", "MEDIUM", "HIGH", "URGENT", name="task_priority"),
        nullable=False,
        server_default=text("'MEDIUM'"),
    )

    status = Column(
        Enum(
            "CREATED",
            "ASSIGNED",
            "IN_PROGRESS",
            "COMPLETED",
            "ON_HOLD",
            "CANCELLED",
            name="task_status",
        ),
        nullable=False,
        server_default=text("'CREATED'"),
    )

    due_date = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    completion_remarks = Column(Text, nullable=True)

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

    related_fir = relationship("FIR", back_populates="tasks")

    related_case_link = relationship(
        "CaseLink",
        foreign_keys=[related_case_link_id],
    )

    assigned_station = relationship("Station", back_populates="tasks")

    assigned_user = relationship(
        "User",
        foreign_keys=[assigned_to],
    )

    creator = relationship(
        "User",
        foreign_keys=[created_by],
    )