
from datetime import date, time, datetime
from typing import Optional, Literal

from pydantic import BaseModel, ConfigDict, Field


CourtType = Literal[
    "DISTRICT_COURT",
    "SESSIONS_COURT",
    "HIGH_COURT",
    "SUPREME_COURT",
    "MAGISTRATE_COURT",
    "SPECIAL_COURT",
    "OTHER",
]

CourtStatus = Literal[
    "PENDING_FILING",
    "FILED",
    "UNDER_TRIAL",
    "DISPOSED",
    "TRANSFERRED",
    "WITHDRAWN",
    "CLOSED",
]

FinalOutcome = Literal[
    "NOT_DECIDED",
    "CONVICTED",
    "ACQUITTED",
    "PARTLY_CONVICTED",
    "DISMISSED",
    "WITHDRAWN",
    "TRANSFERRED",
    "OTHER",
]

HearingStatus = Literal[
    "SCHEDULED",
    "COMPLETED",
    "POSTPONED",
    "CANCELLED",
]

DocumentType = Literal[
    "COURT_ORDER",
    "SUMMONS",
    "WARRANT",
    "CHARGE_SHEET",
    "JUDGMENT",
    "BAIL_ORDER",
    "NOTICE",
    "APPLICATION",
    "OTHER",
]

ParticipantType = Literal[
    "OFFICER",
    "WITNESS",
    "PROSECUTOR",
    "OTHER",
]

AttendanceStatus = Literal[
    "PRESENT",
    "ABSENT",
    "EXCUSED",
    "NOT_RECORDED",
]

SummonsStatus = Literal[
    "NOT_REQUIRED",
    "ISSUED",
    "SERVED",
    "NOT_SERVED",
    "UNKNOWN",
]


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# =========================================================
# COURT CASE
# =========================================================

class CourtCaseCreate(BaseModel):
    case_number: str = Field(min_length=1, max_length=100)
    case_title: str = Field(min_length=1, max_length=255)

    court_name: str = Field(min_length=1, max_length=200)
    court_type: CourtType = "OTHER"

    court_district: Optional[str] = Field(default=None, max_length=100)
    court_state: str = Field(default="Maharashtra", max_length=100)
    courtroom_number: Optional[str] = Field(default=None, max_length=50)

    judge_name: Optional[str] = Field(default=None, max_length=150)
    prosecutor_name: Optional[str] = Field(default=None, max_length=150)

    filing_date: Optional[date] = None
    judgment_date: Optional[date] = None

    case_status: CourtStatus = "PENDING_FILING"
    final_outcome: FinalOutcome = "NOT_DECIDED"

    remarks: Optional[str] = None

    fir_ids: list[int] = Field(min_length=1)


class CourtCaseUpdate(BaseModel):
    case_number: Optional[str] = Field(default=None, max_length=100)
    case_title: Optional[str] = Field(default=None, max_length=255)
    court_name: Optional[str] = Field(default=None, max_length=200)
    court_type: Optional[CourtType] = None
    court_district: Optional[str] = Field(default=None, max_length=100)
    court_state: Optional[str] = Field(default=None, max_length=100)
    courtroom_number: Optional[str] = Field(default=None, max_length=50)
    judge_name: Optional[str] = Field(default=None, max_length=150)
    prosecutor_name: Optional[str] = Field(default=None, max_length=150)
    filing_date: Optional[date] = None
    judgment_date: Optional[date] = None
    case_status: Optional[CourtStatus] = None
    final_outcome: Optional[FinalOutcome] = None
    remarks: Optional[str] = None


class CourtCaseOut(ORMBase):
    id: int
    case_number: str
    case_title: str
    court_name: str
    court_type: str

    court_district: Optional[str]
    court_state: str
    courtroom_number: Optional[str]

    judge_name: Optional[str]
    prosecutor_name: Optional[str]

    filing_date: Optional[date]
    judgment_date: Optional[date]

    case_status: str
    final_outcome: str
    remarks: Optional[str]

    station_id: int
    created_by: int
    updated_by: Optional[int]

    created_at: Optional[datetime]
    updated_at: Optional[datetime]


# =========================================================
# FIR MAPPING
# =========================================================

class CourtFIRMappingCreate(BaseModel):
    fir_ids: list[int] = Field(min_length=1)


# =========================================================
# HEARINGS
# =========================================================

class HearingCreate(BaseModel):
    hearing_date: date
    hearing_time: Optional[time] = None

    courtroom_number: Optional[str] = Field(default=None, max_length=50)
    hearing_purpose: str = Field(min_length=1, max_length=255)

    hearing_status: HearingStatus = "SCHEDULED"

    hearing_outcome: Optional[str] = None
    next_hearing_date: Optional[date] = None

    presiding_judge: Optional[str] = Field(default=None, max_length=150)
    remarks: Optional[str] = None


class HearingUpdate(BaseModel):
    hearing_date: Optional[date] = None
    hearing_time: Optional[time] = None

    courtroom_number: Optional[str] = Field(default=None, max_length=50)
    hearing_purpose: Optional[str] = Field(default=None, max_length=255)

    hearing_status: Optional[HearingStatus] = None

    hearing_outcome: Optional[str] = None
    next_hearing_date: Optional[date] = None

    presiding_judge: Optional[str] = Field(default=None, max_length=150)
    remarks: Optional[str] = None


class HearingOut(ORMBase):
    id: int
    court_case_id: int
    hearing_number: int
    hearing_date: date
    hearing_time: Optional[time]

    courtroom_number: Optional[str]
    hearing_purpose: str
    hearing_status: str

    hearing_outcome: Optional[str]
    next_hearing_date: Optional[date]

    presiding_judge: Optional[str]
    remarks: Optional[str]

    created_by: int
    updated_by: Optional[int]
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


# =========================================================
# ATTENDANCE
# =========================================================

class AttendanceCreate(BaseModel):
    hearing_id: int

    participant_type: ParticipantType
    user_id: Optional[int] = None
    participant_name: str = Field(min_length=1, max_length=150)

    attendance_status: AttendanceStatus = "NOT_RECORDED"
    summons_status: SummonsStatus = "UNKNOWN"

    remarks: Optional[str] = None


class AttendanceUpdate(BaseModel):
    attendance_status: Optional[AttendanceStatus] = None
    summons_status: Optional[SummonsStatus] = None
    remarks: Optional[str] = None


class AttendanceOut(ORMBase):
    id: int
    court_case_id: int
    hearing_id: int

    participant_type: str
    user_id: Optional[int]
    participant_name: str

    attendance_status: str
    summons_status: str

    remarks: Optional[str]
    recorded_by: int
    recorded_at: Optional[datetime]


# =========================================================
# DOCUMENT RESPONSE
# =========================================================

class CourtDocumentOut(ORMBase):
    id: int
    court_case_id: int
    hearing_id: Optional[int]

    document_title: str
    document_type: str

    original_filename: str
    mime_type: Optional[str]
    file_size: Optional[int]
    sha256_hash: Optional[str]

    document_date: Optional[date]
    description: Optional[str]

    uploaded_by: int
    uploaded_at: Optional[datetime]


# =========================================================
# HISTORY
# =========================================================

class CourtHistoryOut(ORMBase):
    id: int
    court_case_id: int

    action_type: str
    description: str

    previous_values: Optional[dict]
    new_values: Optional[dict]

    performed_by: Optional[int]
    performed_at: Optional[datetime]
