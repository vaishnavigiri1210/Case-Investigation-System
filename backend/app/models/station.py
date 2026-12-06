
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    String,
    Text,
    TIMESTAMP,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.mysql import BIGINT as MYSQL_BIGINT
from backend.app.database import Base


class Station(Base):
    __tablename__ = "stations"

    id = Column(
    MYSQL_BIGINT(unsigned=True),
    primary_key=True,
    autoincrement=True,
)

    station_code = Column(String(30), nullable=False, unique=True)
    station_name = Column(String(150), nullable=False)

    district = Column(String(100), nullable=False)
    state = Column(
        String(100),
        nullable=False,
        server_default=text("'Maharashtra'")
    )

    address = Column(Text, nullable=True)
    contact_number = Column(String(20), nullable=True)
    email = Column(String(150), nullable=True)

    is_active = Column(
        Boolean,
        nullable=False,
        server_default=text("1")
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")
    )

    users = relationship(
        "User",
        back_populates="station",
        foreign_keys="User.station_id"
    )

    firs = relationship(
        "FIR",
        back_populates="station"
    )

    tasks = relationship(
        "Task",
        back_populates="assigned_station"
    )
