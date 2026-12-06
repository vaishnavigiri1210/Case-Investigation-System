
from sqlalchemy import (
    Column,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    TIMESTAMP,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import relationship
from sqlalchemy import Boolean, Column
from backend.app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    full_name = Column(String(150), nullable=False)

    email = Column(
        String(150),
        nullable=False,
        unique=True,
    )

    password_hash = Column(String(255), nullable=False)

    badge_number = Column(
        String(50),
        nullable=True,
        unique=True,
    )

    role = Column(
        Enum(
            "ADMIN",
            "STATION_OFFICER",
            "INVESTIGATOR",
            name="user_role",
        ),
        nullable=False,
        server_default=text("'INVESTIGATOR'"),
    )

    phone_number = Column(String(20), nullable=True)

    profile_image_path = Column(
    String(255),
    nullable=True,
)
    is_active = Column(
        Boolean,
        nullable=False,
        server_default=text("1"),
    )

    failed_login_attempts = Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    locked_until = Column(DateTime, nullable=True)
    last_login = Column(DateTime, nullable=True)

    created_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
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

    station = relationship(
        "Station",
        back_populates="users",
        foreign_keys=[station_id],
    )

    created_by_user = relationship(
        "User",
        remote_side=[id],
        foreign_keys=[created_by],
        back_populates="created_users",
    )

    created_users = relationship(
        "User",
        foreign_keys=[created_by],
        back_populates="created_by_user",
    )

    case_link_reviews = relationship(
        "CaseLinkReviewHistory",
        foreign_keys="CaseLinkReviewHistory.reviewed_by",
    )
    
    is_chief_officer = Column(
    Boolean,
    nullable=False,
    default=False,
)