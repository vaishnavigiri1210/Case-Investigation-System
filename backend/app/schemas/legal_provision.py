
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# =========================================================
# LEGAL PROVISION RESPONSE
# =========================================================

class LegalProvisionResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    act_name: str
    section_number: str
    section_title: str
    meaning: str
    punishment: str | None = None

    effective_from: date
    effective_until: date | None = None

    is_active: bool


# =========================================================
# MANUAL LEGAL SECTION ADDITION
# Officer manually selects a provision for an FIR.
# =========================================================

class FIRLegalSectionCreate(BaseModel):

    legal_provision_id: int = Field(..., gt=0)

    remarks: str | None = None


# =========================================================
# LEGAL SECTION REVIEW
# Officer accepts or rejects a proposed section.
# =========================================================

class FIRLegalSectionReview(BaseModel):

    review_status: Literal["ACCEPTED", "REJECTED"]

    remarks: str | None = None


# =========================================================
# FIR LEGAL SECTION RESPONSE
# =========================================================

class FIRLegalSectionResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    fir_id: int
    legal_provision_id: int

    suggestion_source: str
    review_status: str
    review_remarks: str | None = None
    is_applied: bool

    reviewed_by: int | None = None
    reviewed_at: datetime | None = None

    remarks: str | None = None
    created_at: datetime | None = None


# =========================================================
# LEGAL PROVISION WITH FIR LINK DETAILS
# =========================================================

class FIRLegalSectionDetailResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    fir_id: int
    suggestion_source: str
    review_status: str
    is_applied: bool
    review_remarks: str | None = None
    reviewed_by: int | None = None
    reviewed_at: datetime | None = None
    remarks: str | None = None

    legal_provision: LegalProvisionResponse
