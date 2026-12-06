from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    TIMESTAMP,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship

from backend.app.database import Base


class CoordinationRequest(Base):
    __tablename__ = "coordination_requests"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    request_type = Column(
        Enum(
            "REFERRAL",
            "TRANSFER",
            "EVIDENCE",
            name="coordination_request_type",
        ),
        nullable=False,
    )

    fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    evidence_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "evidence.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    from_station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    to_station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    requested_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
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

    request_message = Column(Text, nullable=True)
    decision_message = Column(Text, nullable=True)

    status = Column(
        Enum(
            "PENDING",
            "APPROVED",
            "REJECTED",
            "COMPLETED",
            "CANCELLED",
            name="coordination_request_status",
        ),
        nullable=False,
        server_default=text("'PENDING'"),
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    reviewed_at = Column(DateTime, nullable=True)

    fir = relationship("FIR", foreign_keys=[fir_id])
    evidence = relationship("Evidence", foreign_keys=[evidence_id])

    from_station = relationship(
        "Station",
        foreign_keys=[from_station_id],
    )

    to_station = relationship(
        "Station",
        foreign_keys=[to_station_id],
    )

    requester = relationship(
        "User",
        foreign_keys=[requested_by],
    )

    reviewer = relationship(
        "User",
        foreign_keys=[reviewed_by],
    )

    audit_logs = relationship(
        "CoordinationAuditLog",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="CoordinationAuditLog.created_at",
    )


class CoordinationAuditLog(Base):
    __tablename__ = "coordination_audit_logs"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    request_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "coordination_requests.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    action = Column(String(60), nullable=False)

    performed_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    details = Column(Text, nullable=True)

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    request = relationship(
        "CoordinationRequest",
        back_populates="audit_logs",
    )

    performer = relationship(
        "User",
        foreign_keys=[performed_by],
    )