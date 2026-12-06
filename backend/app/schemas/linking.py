
import json
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


# =========================================================
# REVIEW STATUS
# =========================================================

ReviewStatus = Literal[
    "PENDING",
    "ACCEPTED",
    "REJECTED",
    "NEEDS_MORE_INFORMATION",
]


# =========================================================
# CASE LINK CREATE
# =========================================================

class CaseLinkCreate(BaseModel):
    fir_id_1: int = Field(gt=0)
    fir_id_2: int = Field(gt=0)


# =========================================================
# COMPARE FIR REQUEST
# =========================================================

class CaseComparisonRequest(BaseModel):
    fir_id_1: int = Field(gt=0)
    fir_id_2: int = Field(gt=0)


# =========================================================
# SIMILARITY SCORE RESPONSE
# =========================================================

class SimilarityScoreResponse(BaseModel):
    fir_1: dict[str, Any]
    fir_2: dict[str, Any]

    attribute_similarities: dict[str, Optional[float]]
    attribute_scores: dict[str, Any]

    math_score: Optional[float] = None
    available_weight: float

    matched_attributes: dict[str, Any]
    different_attributes: dict[str, Any]
    missing_attributes: list[str] = Field(default_factory=list)

    recommendation: str
    triggered_rules: list[str] = Field(default_factory=list)

    explanation: dict[str, Any]

    ml_score: Optional[float] = None
    ml_model_version: Optional[str] = None

    requires_human_review: bool = True


# =========================================================
# CASE LINK REVIEW REQUEST
# =========================================================

class CaseLinkReview(BaseModel):
    review_status: ReviewStatus

    review_remarks: Optional[str] = Field(
        default=None,
        max_length=2000,
    )


# =========================================================
# CASE LINK RESPONSE
# =========================================================

class CaseLinkResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int

    fir_id_1: int
    fir_id_2: int

    math_score: Optional[float] = None
    ml_score: Optional[float] = None
    final_review_score: Optional[float] = None

    matched_attributes: Optional[dict[str, Any]] = None
    different_attributes: Optional[dict[str, Any]] = None
    missing_attributes: Optional[list[str]] = None

    explanation: Optional[dict[str, Any]] = None

    ml_model_version: Optional[str] = None

    review_status: str

    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    review_remarks: Optional[str] = None

    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_validator("explanation", mode="before")
    @classmethod
    def parse_explanation(cls, value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return None

        return value


# =========================================================
# CASE LINK LIST RESPONSE
# =========================================================

class CaseLinkListResponse(BaseModel):

    total: int
    items: list[CaseLinkResponse]


# =========================================================
# REVIEW HISTORY RESPONSE
# =========================================================

class CaseLinkReviewHistoryResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    case_link_id: int

    previous_status: Optional[str] = None
    new_status: str

    review_remarks: Optional[str] = None

    reviewed_by: Optional[int] = None
    reviewed_at: datetime


# =========================================================
# REVIEW HISTORY LIST RESPONSE
# =========================================================

class CaseLinkReviewHistoryListResponse(BaseModel):

    total: int
    items: list[CaseLinkReviewHistoryResponse]
