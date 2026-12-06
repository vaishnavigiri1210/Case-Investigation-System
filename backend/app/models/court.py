
from sqlalchemy import (
    Column,
    BigInteger,
    Integer,
    String,
    Text,
    Date,
    Time,
    TIMESTAMP,
    Enum,
    ForeignKey,
    JSON,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT

from backend.app.database import Base


# =========================================================
# 1. COURT CASES
# =========================================================

class CourtCase(Base):
    __tablename__ = "court_cases"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    case_number = Column(String(100), nullable=False)
    case_title = Column(String(255), nullable=False)

    court_name = Column(String(200), nullable=False)

    court_type = Column(
        Enum(
            "DISTRICT_COURT",
            "SESSIONS_COURT",
            "HIGH_COURT",
            "SUPREME_COURT",
            "MAGISTRATE_COURT",
            "SPECIAL_COURT",
            "OTHER",
            name="court_type_enum",
        ),
        nullable=False,
        server_default=text("'OTHER'"),
    )

    court_district = Column(String(100), nullable=True)
    court_state = Column(String(100), nullable=False,
                         server_default=text("'Maharashtra'"))
    courtroom_number = Column(String(50), nullable=True)

    judge_name = Column(String(150), nullable=True)
    prosecutor_name = Column(String(150), nullable=True)

    filing_date = Column(Date, nullable=True)
    judgment_date = Column(Date, nullable=True)

    case_status = Column(
        Enum(
            "PENDING_FILING",
            "FILED",
            "UNDER_TRIAL",
            "DISPOSED",
            "TRANSFERRED",
            "WITHDRAWN",
            "CLOSED",
            name="court_case_status_enum",
        ),
        nullable=False,
        server_default=text("'PENDING_FILING'"),
    )

    final_outcome = Column(
        Enum(
            "NOT_DECIDED",
            "CONVICTED",
            "ACQUITTED",
            "PARTLY_CONVICTED",
            "DISMISSED",
            "WITHDRAWN",
            "TRANSFERRED",
            "OTHER",
            name="court_final_outcome_enum",
        ),
        nullable=False,
        server_default=text("'NOT_DECIDED'"),
    )

    remarks = Column(Text, nullable=True)

    station_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "stations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    created_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    updated_by = Column(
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


# =========================================================
# 2. COURT CASE - FIR MAPPING
# =========================================================

class CourtCaseFIR(Base):
    __tablename__ = "court_case_firs"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    court_case_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_cases.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    fir_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "firs.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    added_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    added_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


# =========================================================
# 3. COURT HEARINGS
# =========================================================

class CourtHearing(Base):
    __tablename__ = "court_hearings"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    court_case_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_cases.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    hearing_number = Column(Integer, nullable=False)
    hearing_date = Column(Date, nullable=False)
    hearing_time = Column(Time, nullable=True)

    courtroom_number = Column(String(50), nullable=True)
    hearing_purpose = Column(String(255), nullable=False)

    hearing_status = Column(
        Enum(
            "SCHEDULED",
            "COMPLETED",
            "POSTPONED",
            "CANCELLED",
            name="court_hearing_status_enum",
        ),
        nullable=False,
        server_default=text("'SCHEDULED'"),
    )

    hearing_outcome = Column(Text, nullable=True)
    next_hearing_date = Column(Date, nullable=True)

    presiding_judge = Column(String(150), nullable=True)
    remarks = Column(Text, nullable=True)

    created_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    updated_by = Column(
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


# =========================================================
# 4. COURT DOCUMENTS
# =========================================================

class CourtDocument(Base):
    __tablename__ = "court_documents"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    court_case_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_cases.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    hearing_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_hearings.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    document_title = Column(String(200), nullable=False)

    document_type = Column(
        Enum(
            "COURT_ORDER",
            "SUMMONS",
            "WARRANT",
            "CHARGE_SHEET",
            "JUDGMENT",
            "BAIL_ORDER",
            "NOTICE",
            "APPLICATION",
            "OTHER",
            name="court_document_type_enum",
        ),
        nullable=False,
        server_default=text("'OTHER'"),
    )

    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    storage_path = Column(String(500), nullable=False)

    mime_type = Column(String(150), nullable=True)
    file_size = Column(BIGINT(unsigned=True), nullable=True)
    sha256_hash = Column(String(64), nullable=True)

    document_date = Column(Date, nullable=True)
    description = Column(Text, nullable=True)

    uploaded_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    uploaded_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


# =========================================================
# 5. COURT ATTENDANCE
# =========================================================

class CourtAttendance(Base):
    __tablename__ = "court_attendance"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    court_case_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_cases.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    hearing_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_hearings.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    participant_type = Column(
        Enum(
            "OFFICER",
            "WITNESS",
            "PROSECUTOR",
            "OTHER",
            name="court_participant_type_enum",
        ),
        nullable=False,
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

    participant_name = Column(String(150), nullable=False)

    attendance_status = Column(
        Enum(
            "PRESENT",
            "ABSENT",
            "EXCUSED",
            "NOT_RECORDED",
            name="court_attendance_status_enum",
        ),
        nullable=False,
        server_default=text("'NOT_RECORDED'"),
    )

    summons_status = Column(
        Enum(
            "NOT_REQUIRED",
            "ISSUED",
            "SERVED",
            "NOT_SERVED",
            "UNKNOWN",
            name="court_summons_status_enum",
        ),
        nullable=False,
        server_default=text("'UNKNOWN'"),
    )

    remarks = Column(Text, nullable=True)

    recorded_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    recorded_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


# =========================================================
# 6. COURT CASE HISTORY
# =========================================================

class CourtCaseHistory(Base):
    __tablename__ = "court_case_history"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    court_case_id = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "court_cases.id",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    action_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)

    # SQL database uses JSON columns, so Python model also uses JSON.
    previous_values = Column(JSON, nullable=True)
    new_values = Column(JSON, nullable=True)

    performed_by = Column(
        BIGINT(unsigned=True),
        ForeignKey(
            "users.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    performed_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
