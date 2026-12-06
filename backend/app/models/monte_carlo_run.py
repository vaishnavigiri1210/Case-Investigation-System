from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    ForeignKey,
    Enum,
    JSON,
    TIMESTAMP,
    text,
    Index,
)
from sqlalchemy.dialects import mysql

from backend.app.database import Base


class MonteCarloRun(Base):
    __tablename__ = "monte_carlo_runs"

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

    created_by = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="RESTRICT", onupdate="CASCADE"),
        nullable=False,
    )

    iterations = Column(
        Integer,
        nullable=False,
        default=5000,
        server_default="5000",
    )

    random_seed = Column(BigInteger, nullable=True)

    simulation_config = Column(JSON, nullable=True)

    result_summary = Column(JSON, nullable=True)

    simulation_status = Column(
        Enum(
            "COMPLETED",
            "FAILED",
            name="monte_carlo_status",
        ),
        nullable=False,
        default="COMPLETED",
        server_default="COMPLETED",
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        Index("idx_monte_carlo_allocation", "allocation_run_id"),
        Index("idx_monte_carlo_creator", "created_by"),
        Index("idx_monte_carlo_created", "created_at"),
    )