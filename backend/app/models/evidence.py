
from sqlalchemy import (
    Column,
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


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    reference_number = Column(
        String(150),
        nullable=False,
        unique=True,
        index=True,
    )

    # NULL means evidence is not yet linked to an FIR.
    fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    custodian_station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    link_status = Column(
        Enum(
            "UNLINKED",
            "SUGGESTED",
            "VERIFIED",
            "REJECTED",
            name="evidence_link_status",
        ),
        nullable=False,
        server_default=text("'VERIFIED'"),
        index=True,
    )

    uploaded_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    evidence_title = Column(
        String(200),
        nullable=False,
    )

    evidence_type = Column(
        Enum(
            "IMAGE",
            "VIDEO",
            "DOCUMENT",
            "AUDIO",
            "OTHER",
            name="evidence_type",
        ),
        nullable=False,
        server_default=text("'OTHER'"),
        index=True,
    )

    original_filename = Column(
        String(255),
        nullable=False,
    )

    stored_filename = Column(
        String(255),
        nullable=False,
    )

    file_path = Column(
        String(500),
        nullable=False,
    )

    mime_type = Column(
        String(150),
        nullable=True,
    )

    file_size = Column(
        BIGINT(unsigned=True),
        nullable=True,
    )

    file_hash = Column(
        String(128),
        nullable=True,
        index=True,
    )

    description = Column(
        Text,
        nullable=True,
    )

    uploaded_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    # Relationships
    fir = relationship(
        "FIR",
        back_populates="evidence_records",
        foreign_keys=[fir_id],
    )

    uploader = relationship(
        "User",
        foreign_keys=[uploaded_by],
    )

    custodian_station = relationship(
        "Station",
        foreign_keys=[custodian_station_id],
    )
