
# =========================================================
# POLICE CASE SYSTEM - MODEL REGISTRY
# =========================================================

# Station and User
from backend.app.models.station import Station
from backend.app.models.user import User

# FIR and Related Entities
from backend.app.models.fir import (
    FIR,
    Person,
    FIRPerson,
    Vehicle,
    FIRVehicle,
)

# Case Linking
from backend.app.models.case_link import CaseLink
from backend.app.models.case_link_review import CaseLinkReviewHistory

# Evidence and Tasks
from backend.app.models.evidence import Evidence
from backend.app.models.task import Task

# Legal Provision Management
from backend.app.models.legal_provision import (
    LegalProvision,
    FIRLegalSection,
)
from backend.app.models.task_submission import TaskSubmission, TaskAttachment
# Court Tracking
from backend.app.models.court import (
    CourtCase,
    CourtCaseFIR,
    CourtHearing,
    CourtDocument,
    CourtAttendance,
    CourtCaseHistory,
)
from backend.app.models.investigation_intelligence import (
    InvestigationChainLink,
    InvestigationEvent,
)
# Cross-Station Coordination
from backend.app.models.coordination import (
    CoordinationRequest,
    CoordinationAuditLog,
)

# Module 18 - Centralized Audit and Notifications
from backend.app.models.audit_log import AuditLog
from backend.app.models.notification import Notification
from backend.app.models.investigator_resource_profile import (
    InvestigatorResourceProfile,
)

from backend.app.models.allocation_run import AllocationRun

from backend.app.models.allocation_recommendation import (
    AllocationRecommendation,
)

from backend.app.models.monte_carlo_run import MonteCarloRun

__all__ = [
    "Station",
    "User",

    "FIR",
    "Person",
    "FIRPerson",
    "Vehicle",
    "FIRVehicle",

    "CaseLink",
    "CaseLinkReviewHistory",

    "Evidence",
    "Task",

    "LegalProvision",
    "FIRLegalSection",

    "CourtCase",
    "CourtCaseFIR",
    "CourtHearing",
    "CourtDocument",
    "CourtAttendance",
    "CourtCaseHistory",

    "CoordinationRequest",
    "CoordinationAuditLog",

    "AuditLog",
    "Notification",
    "InvestigationChainLink",
    "InvestigationEvent",
]
