
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


# --------------------------------------------------
# ASSIGNED INVESTIGATOR RESPONSE
# --------------------------------------------------

class TaskAssignedInvestigator(BaseModel):
    id: int
    full_name: str
    email: Optional[str] = None


# --------------------------------------------------
# TASK CREATE
# --------------------------------------------------

class TaskCreate(BaseModel):
    task_title: str = Field(min_length=3, max_length=200)
    task_description: Optional[str] = None
    task_category: Optional[str] = Field(default=None, max_length=80)

    related_fir_id: Optional[int] = Field(default=None, gt=0)
    related_case_link_id: Optional[int] = Field(default=None, gt=0)

    assigned_station_id: int = Field(gt=0)

    # Investigator assignment is handled by backend allocator.
    # Do not accept assigned_to from frontend.

    priority: str = Field(
        default="MEDIUM",
        pattern="^(LOW|MEDIUM|HIGH|URGENT)$",
    )

    required_skill: str = Field(
        min_length=2,
        max_length=100,
    )

    estimated_duration_days: Optional[float] = Field(default=None, gt=0)
    min_duration_days: Optional[float] = Field(default=None, gt=0)
    max_duration_days: Optional[float] = Field(default=None, gt=0)

    due_date: Optional[datetime] = None

    @model_validator(mode="after")
    def validate_duration_range(self):
        values = [
            self.min_duration_days,
            self.estimated_duration_days,
            self.max_duration_days,
        ]

        if all(value is not None for value in values):
            if not (
                self.min_duration_days
                <= self.estimated_duration_days
                <= self.max_duration_days
            ):
                raise ValueError(
                    "Duration must satisfy min <= estimated <= max."
                )

        if (
            self.min_duration_days is not None
            and self.max_duration_days is not None
            and self.min_duration_days > self.max_duration_days
        ):
            raise ValueError(
                "Minimum duration cannot exceed maximum duration."
            )

        return self


# --------------------------------------------------
# TASK UPDATE
# --------------------------------------------------

class TaskUpdate(BaseModel):
    task_title: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=200,
    )

    task_description: Optional[str] = None
    task_category: Optional[str] = Field(default=None, max_length=80)

    priority: Optional[str] = Field(
        default=None,
        pattern="^(LOW|MEDIUM|HIGH|URGENT)$",
    )

    required_skill: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    estimated_duration_days: Optional[float] = Field(default=None, gt=0)
    min_duration_days: Optional[float] = Field(default=None, gt=0)
    max_duration_days: Optional[float] = Field(default=None, gt=0)

    due_date: Optional[datetime] = None


# --------------------------------------------------
# TASK STATUS UPDATE
# --------------------------------------------------

class TaskStatusUpdate(BaseModel):
    status: str = Field(
        pattern="^(CREATED|ASSIGNED|IN_PROGRESS|COMPLETED|ON_HOLD|CANCELLED)$"
    )

    completion_remarks: Optional[str] = None


# --------------------------------------------------
# TASK RESPONSE
# --------------------------------------------------


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_title: str
    task_description: Optional[str] = None
    task_category: Optional[str] = None

    generation_source: str
    generation_status: Optional[str] = None
    required_skill: Optional[str] = None

    estimated_duration_days: Optional[float] = None
    min_duration_days: Optional[float] = None
    max_duration_days: Optional[float] = None

    related_fir_id: Optional[int] = None
    related_case_link_id: Optional[int] = None

    assigned_station_id: int
    station_id: Optional[int] = None
    station_name: Optional[str] = None

    assigned_to: Optional[int] = None
    assigned_investigator: Optional[TaskAssignedInvestigator] = None

    created_by: int

    priority: str
    status: str

    due_date: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    completion_remarks: Optional[str] = None

    created_at: datetime
    updated_at: datetime

    auto_allocation: Optional[dict] = None



# --------------------------------------------------
# TASK LIST RESPONSE
# --------------------------------------------------

class TaskListResponse(BaseModel):
    total: int
    items: list[TaskResponse]


# --------------------------------------------------
# STATION OPTION
# --------------------------------------------------

class TaskStationOption(BaseModel):
    id: int
    station_code: str
    station_name: str
    district: str


# --------------------------------------------------
# INVESTIGATOR OPTION
# --------------------------------------------------

class TaskInvestigatorOption(BaseModel):
    id: int
    full_name: str
    email: str
    badge_number: Optional[str] = None


# --------------------------------------------------
# FIR OPTION
# --------------------------------------------------

class TaskFIROption(BaseModel):
    id: int
    fir_number: str
    title: str
    station_id: int


# --------------------------------------------------
# CASE LINK OPTION
# --------------------------------------------------

class TaskCaseLinkOption(BaseModel):
    id: int
    fir_id_1: int
    fir_id_2: int
    review_status: str
    label: str


# --------------------------------------------------
# TASK OPTIONS RESPONSE
# --------------------------------------------------

class TaskOptionsResponse(BaseModel):
    stations: list[TaskStationOption]
    investigators: list[TaskInvestigatorOption]
    firs: list[TaskFIROption]
    case_links: list[TaskCaseLinkOption]

    required_skills: list[str] = Field(default_factory=list)
    selected_station_id: Optional[int] = None


# --------------------------------------------------
# TASK GENERATION REVIEW
# --------------------------------------------------

class TaskGenerationReview(BaseModel):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    remarks: Optional[str] = None


# --------------------------------------------------
# TASK GENERATION RESPONSE
# --------------------------------------------------

class TaskGenerationResponse(BaseModel):
    fir_id: int
    generated_count: int
    skipped_existing_count: int
    tasks: list[TaskResponse]
