
from sqlalchemy import Column, String, Text, TIMESTAMP, ForeignKey, text
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship

from backend.app.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    user_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    action = Column(String(100), nullable=False)
    entity_type = Column(String(100), nullable=True)

    entity_id = Column(
        BIGINT(unsigned=True),
        nullable=True,
    )

    description = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    user = relationship(
        "User",
        foreign_keys=[user_id],
    )
