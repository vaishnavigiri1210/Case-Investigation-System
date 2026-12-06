from sqlalchemy import (
    Column,
    String,
    Integer,
    ForeignKey,
    Enum,
    JSON,
    TIMESTAMP,
    text,
    Index,
)
from sqlalchemy.dialects import mysql

from backend.app.database import Base


class AllocationRun(Base):
    __tablename__ = "allocation_runs"

    id = Column(
        mysql.BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    station_id = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("stations.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )

    created_by = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="RESTRICT", onupdate="CASCADE"),
        nullable=False,
    )

    strategy = Column(
        String(40),
        nullable=False,
        default="BALANCED",
        server_default="BALANCED",
    )

    run_status = Column(
        Enum(
            "COMPLETED",
            "FAILED",
            "CANCELLED",
            name="allocation_run_status",
        ),
        nullable=False,
        default="COMPLETED",
        server_default="COMPLETED",
    )

    configuration = Column(JSON, nullable=True)

    result_summary = Column(JSON, nullable=True)

    total_tasks = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    recommended_tasks = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    unallocated_tasks = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        Index("idx_allocation_runs_station", "station_id"),
        Index("idx_allocation_runs_creator", "created_by"),
        Index("idx_allocation_runs_created", "created_at"),
    )