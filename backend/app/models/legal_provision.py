
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    TIMESTAMP,
    func,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship

from backend.app.database import Base


# =========================================================
# LEGAL PROVISIONS
# Stores IPC and BNS legal sections.
# =========================================================

class LegalProvision(Base):

    __tablename__ = "legal_provisions"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    act_name = Column(String(150), nullable=False)

    section_number = Column(String(30), nullable=False)

    section_title = Column(String(255), nullable=False)

    meaning = Column(Text, nullable=False)

    punishment = Column(Text, nullable=True)

    effective_from = Column(Date, nullable=False)

    effective_until = Column(Date, nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    # Relationships
    fir_links = relationship(
        "FIRLegalSection",
        back_populates="legal_provision",
    )


# =========================================================
# FIR LEGAL SECTIONS
# Connects FIR records with their legal provisions.
# =========================================================

class FIRLegalSection(Base):

    __tablename__ = "fir_legal_sections"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        nullable=False,
    )

    legal_provision_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "legal_provisions.id",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        nullable=False,
    )

    suggestion_source = Column(
        Enum(
            "RULE_BASED",
            "AI_ML",
            "MANUAL",
            name="suggestion_source_enum",
        ),
        nullable=False,
        default="MANUAL",
        server_default="MANUAL",
    )

    review_status = Column(
        Enum(
            "PROPOSED",
            "ACCEPTED",
            "REJECTED",
            name="review_status_enum",
        ),
        nullable=False,
        default="PROPOSED",
        server_default="PROPOSED",
    )

    is_applied = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="0",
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

    reviewed_at = Column(DateTime, nullable=True)

    remarks = Column(Text, nullable=True)
    review_remarks = Column(Text, nullable=True)

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    # Relationships
    fir = relationship(
        "FIR",
        back_populates="legal_sections",
    )

    legal_provision = relationship(
        "LegalProvision",
        back_populates="fir_links",
    )

    reviewer = relationship(
        "User",
        foreign_keys=[reviewed_by],
    )
