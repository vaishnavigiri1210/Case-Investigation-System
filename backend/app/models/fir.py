
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    DECIMAL,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    TIMESTAMP,
    Time,
    text,
)
from sqlalchemy.orm import relationship

from backend.app.database import Base

from sqlalchemy.dialects.mysql import BIGINT as MYSQL_BIGINT
# =========================================================
# 1. FIR MODEL
# =========================================================

class FIR(Base):
    __tablename__ = "firs"

    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    fir_number = Column(
        String(50),
        nullable=False
    )

    station_id = Column(
        BigInteger,
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT"
        ),
        nullable=False
    )

    registered_by = Column(
        BigInteger,
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT"
        ),
        nullable=False
    )

    # FIR Information
    title = Column(
        String(200),
        nullable=False
    )

    description = Column(
        Text,
        nullable=False
    )

    incident_type = Column(
        String(100),
        nullable=False
    )

    crime_category = Column(
        String(100),
        nullable=True
    )

    incident_date = Column(
        DateTime,
        nullable=False
    )

    incident_time = Column(
        Time,
        nullable=True
    )

    incident_location = Column(
        String(255),
        nullable=False
    )

    city = Column(
        String(100),
        nullable=True
    )

    district = Column(
        String(100),
        nullable=True
    )

    state = Column(
        String(100),
        nullable=True,
        server_default=text("'Maharashtra'")
    )

    latitude = Column(
        DECIMAL(10, 7),
        nullable=True
    )

    longitude = Column(
        DECIMAL(10, 7),
        nullable=True
    )

    modus_operandi = Column(
        Text,
        nullable=True
    )

    crime_type_id = Column(
    BigInteger,
    nullable=True,
    index=True
)
    # Applicable law
    law_regime = Column(
        Enum(
            "IPC",
            "BNS",
            name="fir_law_regime"
        ),
        nullable=True
    )

    # Investigating Officer Assignment
    assigned_to = Column(
        BigInteger,
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL"
        ),
        nullable=True
    )

    assigned_by = Column(
        BigInteger,
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL"
        ),
        nullable=True
    )

    assigned_at = Column(
        DateTime,
        nullable=True
    )

    # FIR Status
    status = Column(
        Enum(
            "REGISTERED",
            "UNDER_INVESTIGATION",
            "PENDING",
            "SOLVED",
            "CLOSED",
            name="fir_status"
        ),
        nullable=False,
        server_default=text("'REGISTERED'")
    )

    priority = Column(
        Enum(
            "LOW",
            "MEDIUM",
            "HIGH",
            "CRITICAL",
            name="fir_priority"
        ),
        nullable=False,
        server_default=text("'MEDIUM'")
    )

    remarks = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text(
            "CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        )
    )

    # -----------------------------------------------------
    # Relationships
    # -----------------------------------------------------
    legal_sections = relationship(
    "FIRLegalSection",
    back_populates="fir",
    cascade="all, delete-orphan",
)
    station = relationship(
        "Station",
        back_populates="firs"
    )

    registered_user = relationship(
        "User",
        foreign_keys=[registered_by]
    )

    assigned_investigator = relationship(
        "User",
        foreign_keys=[assigned_to]
    )

    assigning_officer = relationship(
        "User",
        foreign_keys=[assigned_by]
    )

    fir_persons = relationship(
        "FIRPerson",
        back_populates="fir",
        cascade="all, delete-orphan"
    )

    fir_vehicles = relationship(
        "FIRVehicle",
        back_populates="fir",
        cascade="all, delete-orphan"
    )

    evidence_records = relationship(
        "Evidence",
        back_populates="fir",
        cascade="all, delete-orphan"
    )

    case_links_as_first = relationship(
        "CaseLink",
        foreign_keys="CaseLink.fir_id_1",
        back_populates="fir_1",
        cascade="all, delete-orphan"
    )

    case_links_as_second = relationship(
        "CaseLink",
        foreign_keys="CaseLink.fir_id_2",
        back_populates="fir_2",
        cascade="all, delete-orphan"
    )

    tasks = relationship(
        "Task",
        back_populates="related_fir"
    )


# =========================================================
# 2. PERSON MODEL
# =========================================================

class Person(Base):
    __tablename__ = "persons"

    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    full_name = Column(
        String(150),
        nullable=False
    )

    alias_name = Column(
        String(150),
        nullable=True
    )

    age = Column(
        Integer,
        nullable=True
    )

    gender = Column(
        String(30),
        nullable=True
    )

    contact_number = Column(
        String(20),
        nullable=True
    )

    email = Column(
        String(150),
        nullable=True
    )

    address = Column(
        Text,
        nullable=True
    )

    identification_reference = Column(
        String(100),
        nullable=True
    )

    description = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text(
            "CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        )
    )

    fir_persons = relationship(
        "FIRPerson",
        back_populates="person"
    )


# =========================================================
# 3. FIR PERSON RELATIONSHIP MODEL
# =========================================================

class FIRPerson(Base):
    __tablename__ = "fir_persons"

    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    fir_id = Column(
        BigInteger,
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="CASCADE"
        ),
        nullable=False
    )

    person_id = Column(
        BigInteger,
        ForeignKey(
            "persons.id",
            onupdate="CASCADE",
            ondelete="RESTRICT"
        ),
        nullable=False
    )

    person_role = Column(
        Enum(
            "COMPLAINANT",
            "VICTIM",
            "WITNESS",
            "SUSPECT",
            "OTHER",
            name="person_role"
        ),
        nullable=False
    )

    remarks = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )

    fir = relationship(
        "FIR",
        back_populates="fir_persons"
    )

    person = relationship(
        "Person",
        back_populates="fir_persons"
    )


# =========================================================
# 4. VEHICLE MODEL
# =========================================================

class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    registration_number = Column(
        String(30),
        nullable=False
    )

    vehicle_type = Column(
        String(60),
        nullable=True
    )

    brand = Column(
        String(100),
        nullable=True
    )

    model = Column(
        String(100),
        nullable=True
    )

    color = Column(
        String(50),
        nullable=True
    )

    description = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )

    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text(
            "CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        )
    )

    fir_vehicles = relationship(
        "FIRVehicle",
        back_populates="vehicle"
    )


# =========================================================
# 5. FIR VEHICLE RELATIONSHIP MODEL
# =========================================================

class FIRVehicle(Base):
    __tablename__ = "fir_vehicles"

    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    fir_id = Column(
        BigInteger,
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="CASCADE"
        ),
        nullable=False
    )

    vehicle_id = Column(
        BigInteger,
        ForeignKey(
            "vehicles.id",
            onupdate="CASCADE",
            ondelete="RESTRICT"
        ),
        nullable=False
    )

    remarks = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )

    fir = relationship(
        "FIR",
        back_populates="fir_vehicles"
    )

    vehicle = relationship(
        "Vehicle",
        back_populates="fir_vehicles"
    )
