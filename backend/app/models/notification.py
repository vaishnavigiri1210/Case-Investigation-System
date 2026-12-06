
from sqlalchemy import (
    Column,
    String,
    Text,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    TIMESTAMP,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship

from backend.app.database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    recipient_user_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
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
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    notification_type = Column(
        String(60),
        nullable=False,
    )

    title = Column(
        String(180),
        nullable=False,
    )

    message = Column(
        Text,
        nullable=False,
    )

    related_entity_type = Column(
        String(80),
        nullable=True,
    )

    related_entity_id = Column(
        BIGINT(unsigned=True),
        nullable=True,
    )

    priority = Column(
        Enum(
            "LOW",
            "NORMAL",
            "HIGH",
            "URGENT",
            name="notification_priority",
        ),
        nullable=False,
        server_default=text("'NORMAL'"),
    )

    is_read = Column(
        Boolean,
        nullable=False,
        server_default=text("0"),
    )

    read_at = Column(
        DateTime,
        nullable=True,
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    recipient = relationship(
        "User",
        foreign_keys=[recipient_user_id],
    )

    creator = relationship(
        "User",
        foreign_keys=[created_by],
    )

    station = relationship(
        "Station",
        foreign_keys=[station_id],
    )
