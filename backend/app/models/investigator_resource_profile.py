from sqlalchemy import (
    Column,
    Integer,
    ForeignKey,
    Boolean,
    Numeric,
    JSON,
    TIMESTAMP,
    text,
    Index,
)
from sqlalchemy.dialects import mysql

from backend.app.database import Base


class InvestigatorResourceProfile(Base):
    __tablename__ = "investigator_resource_profiles"

    id = Column(
        mysql.BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    user_id = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
        unique=True,
    )

    skills = Column(JSON, nullable=True)

    max_active_tasks = Column(
        Integer,
        nullable=False,
        default=10,
        server_default="10",
    )

    availability_probability = Column(
        Numeric(5, 4),
        nullable=False,
        default=1.0000,
        server_default="1.0000",
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )

    updated_by = Column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        Index("idx_resource_profile_active", "is_active"),
    )