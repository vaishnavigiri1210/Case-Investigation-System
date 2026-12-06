
from sqlalchemy import (
    Column,
    String,
    Text,
    DateTime,
    Enum,
    ForeignKey,
    TIMESTAMP,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT

from backend.app.database import Base


class InvestigationChainLink(Base):
    __tablename__ = "investigation_chain_links"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    source_type = Column(
        Enum(
            "FIR",
            "PERSON",
            "VEHICLE",
            "EVIDENCE",
            "LOCATION",
            name="investigation_source_entity_type",
        ),
        nullable=False,
    )

    source_id = Column(
        BIGINT(unsigned=True),
        nullable=False,
    )

    source_label = Column(
        String(255),
        nullable=False,
    )

    target_type = Column(
        Enum(
            "FIR",
            "PERSON",
            "VEHICLE",
            "EVIDENCE",
            "LOCATION",
            name="investigation_target_entity_type",
        ),
        nullable=False,
    )

    target_id = Column(
        BIGINT(unsigned=True),
        nullable=False,
    )

    target_label = Column(
        String(255),
        nullable=False,
    )

    relation_type = Column(
        String(100),
        nullable=False,
    )

    description = Column(
        Text,
        nullable=True,
    )

    review_status = Column(
        Enum(
            "PENDING",
            "VERIFIED",
            "REJECTED",
            name="investigation_chain_review_status",
        ),
        nullable=False,
        server_default=text("'PENDING'"),
        index=True,
    )

    created_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            onupdate="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    reviewed_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            onupdate="CASCADE",
        ),
        nullable=True,
    )

    reviewed_at = Column(
        DateTime,
        nullable=True,
    )

    review_remarks = Column(
        Text,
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
        server_default=text(
            "CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        ),
    )


class InvestigationEvent(Base):
    __tablename__ = "investigation_events"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    event_type = Column(
        String(80),
        nullable=False,
        index=True,
    )

    title = Column(
        String(200),
        nullable=False,
    )

    description = Column(
        Text,
        nullable=True,
    )

    event_date = Column(
        DateTime,
        nullable=False,
        index=True,
    )

    created_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            onupdate="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
