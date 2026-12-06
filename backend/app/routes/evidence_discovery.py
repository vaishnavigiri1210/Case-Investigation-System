
import hashlib
import re

from datetime import datetime
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from fastapi.responses import FileResponse

from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db

from backend.app.models.evidence import Evidence
from backend.app.models.fir import FIR
from backend.app.models.station import Station
from backend.app.models.user import User

from backend.app.models.coordination import (
    CoordinationRequest,
    CoordinationAuditLog,
)

from backend.app.security.authentication import get_current_user

from backend.app.services.audit_service import create_audit_log

from backend.app.services.notification_service import (
    create_notification,
    notify_station_users,
)


router = APIRouter(
    prefix="/api/evidence-discovery",
    tags=["Unlinked Evidence Discovery"],
)


UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "uploads"
    / "evidence"
).resolve()


# =========================================================
# COMMON HELPERS
# =========================================================

def enum_value(value):
    """
    Supports both normal strings and Python Enum values.
    """

    return str(
        getattr(value, "value", value)
    ).upper()


def get_user_role(current_user: User):

    return enum_value(current_user.role)


def require_station_member(current_user: User):

    if get_user_role(current_user) not in {
        "INVESTIGATOR",
        "STATION_OFFICER",
    }:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized for evidence discovery.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account is not assigned to a station.",
        )


def require_chief_officer(current_user: User):

    if get_user_role(current_user) != "STATION_OFFICER":
        raise HTTPException(
            status_code=403,
            detail="Only the Chief Officer can perform this action.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account is not assigned to a station.",
        )

    if not getattr(current_user, "is_chief_officer", False):
        raise HTTPException(
            status_code=403,
            detail="Chief Officer permission is required.",
        )


# =========================================================
# TEXT SIMILARITY BASELINE
# =========================================================

STOP_WORDS = {
    "the", "and", "for", "with", "from",
    "this", "that", "was", "were", "has",
    "have", "had", "into", "near", "after",
    "before", "unknown", "not", "any",
    "incident", "case", "evidence",
}


def tokenize(value):

    if not value:
        return set()

    tokens = set(
        re.findall(
            r"[a-z0-9]+",
            str(value).lower(),
        )
    )

    return {
        token
        for token in tokens
        if len(token) > 2 and token not in STOP_WORDS
    }


def evidence_text(evidence: Evidence):

    return " ".join([
        evidence.evidence_title or "",
        evidence.description or "",
        evidence.original_filename or "",
    ])


def fir_text(fir: FIR):

    return " ".join([
        fir.title or "",
        fir.description or "",
        fir.incident_type or "",
        fir.crime_category or "",
        fir.incident_location or "",
        fir.city or "",
        fir.district or "",
        fir.modus_operandi or "",
    ])


def calculate_metadata_similarity(
    evidence: Evidence,
    fir: FIR,
):

    evidence_tokens = tokenize(
        evidence_text(evidence)
    )

    fir_tokens = tokenize(
        fir_text(fir)
    )

    if not evidence_tokens or not fir_tokens:
        return {
            "score": 0.0,
            "matched_terms": [],
        }

    common = evidence_tokens.intersection(
        fir_tokens
    )

    union = evidence_tokens.union(
        fir_tokens
    )

    score = (
        len(common) / len(union)
        if union
        else 0.0
    )

    return {
        "score": round(score * 100, 2),
        "matched_terms": sorted(common),
    }


# =========================================================
# EVIDENCE LOOKUP
# =========================================================

def get_evidence_or_404(
    db: Session,
    evidence_id: int,
):

    evidence = (
        db.query(Evidence)
        .options(
            joinedload(Evidence.custodian_station),
        )
        .filter(
            Evidence.id == evidence_id
        )
        .first()
    )

    if evidence is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found.",
        )

    return evidence


def get_coordination_request_or_404(
    db: Session,
    request_id: int,
):

    item = (
        db.query(CoordinationRequest)
        .options(
            joinedload(CoordinationRequest.evidence),
            joinedload(CoordinationRequest.fir),
            joinedload(CoordinationRequest.from_station),
            joinedload(CoordinationRequest.to_station),
        )
        .filter(
            CoordinationRequest.id == request_id
        )
        .with_for_update()
        .first()
    )

    if item is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence request not found.",
        )

    if enum_value(item.request_type) != "EVIDENCE":
        raise HTTPException(
            status_code=400,
            detail="This is not an evidence request.",
        )

    return item


def validate_evidence_file(evidence: Evidence):

    if not evidence.file_path:
        raise HTTPException(
            status_code=404,
            detail="Evidence file path is unavailable.",
        )

    file_path = Path(
        evidence.file_path
    ).resolve()

    try:
        file_path.relative_to(UPLOAD_DIR)

    except ValueError:
        raise HTTPException(
            status_code=403,
            detail="Invalid evidence storage path.",
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Evidence file is unavailable.",
        )

    return file_path


def verify_file_hash(
    file_path: Path,
    expected_hash: str,
):

    if not expected_hash:
        raise HTTPException(
            status_code=409,
            detail="Evidence hash is missing.",
        )

    digest = hashlib.sha256()

    try:

        with file_path.open("rb") as source:

            for chunk in iter(
                lambda: source.read(1024 * 1024),
                b"",
            ):
                digest.update(chunk)

    except OSError:

        raise HTTPException(
            status_code=500,
            detail="Unable to read evidence file.",
        )

    actual_hash = digest.hexdigest()

    if actual_hash.lower() != expected_hash.lower():
        raise HTTPException(
            status_code=409,
            detail="Evidence integrity verification failed.",
        )

    return actual_hash


# =========================================================
# 1. DISCOVERABLE EVIDENCE
# =========================================================

@router.get("/available")
def get_available_evidence(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_member(current_user)

    records = (
        db.query(Evidence)
        .options(
            joinedload(Evidence.custodian_station),
        )
        .filter(
            Evidence.custodian_station_id != current_user.station_id,
            Evidence.fir_id.is_(None),
            Evidence.link_status.in_([
                "UNLINKED",
                "SUGGESTED",
            ]),
        )
        .order_by(
            Evidence.uploaded_at.desc()
        )
        .limit(200)
        .all()
    )

    return {
        "total": len(records),

        "items": [
            {
                "id": item.id,
                "reference_number": item.reference_number,
                "evidence_title": item.evidence_title,
                "evidence_type": enum_value(item.evidence_type),
                "description": item.description,
                "link_status": enum_value(item.link_status),
                "custodian_station_id": item.custodian_station_id,
                "custodian_station": (
                    item.custodian_station.station_name
                    if item.custodian_station
                    else None
                ),
                "uploaded_at": item.uploaded_at,
            }
            for item in records
        ],
    }


# =========================================================
# 2. FIND CANDIDATE FIRs
# =========================================================

@router.get("/{evidence_id}/candidates")
def find_candidate_firs(
    evidence_id: int,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_member(current_user)

    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=422,
            detail="Limit must be between 1 and 100.",
        )

    evidence = get_evidence_or_404(
        db,
        evidence_id,
    )

    if evidence.custodian_station_id == current_user.station_id:
        raise HTTPException(
            status_code=400,
            detail="Use another station's evidence for cross-station discovery.",
        )

    if evidence.fir_id is not None:
        raise HTTPException(
            status_code=409,
            detail="This evidence is already linked to an FIR.",
        )

    if enum_value(evidence.link_status) not in {
        "UNLINKED",
        "SUGGESTED",
    }:
        raise HTTPException(
            status_code=409,
            detail="This evidence is not available for discovery.",
        )

    candidates = (
        db.query(
            FIR,
            Station.station_name,
        )
        .join(
            Station,
            Station.id == FIR.station_id,
        )
        .filter(
            FIR.station_id == current_user.station_id,
        )
        .all()
    )

    results = []

    for fir, station_name in candidates:

        similarity = calculate_metadata_similarity(
            evidence,
            fir,
        )

        if similarity["score"] <= 0:
            continue

        results.append({
            "fir_id": fir.id,
            "fir_number": fir.fir_number,
            "fir_title": fir.title,
            "station_id": fir.station_id,
            "station_name": station_name,
            "incident_type": fir.incident_type,
            "incident_location": fir.incident_location,
            "candidate_score": similarity["score"],
            "matched_terms": similarity["matched_terms"],
            "review_required": True,
        })

    results.sort(
        key=lambda item: item["candidate_score"],
        reverse=True,
    )

    return {
        "evidence_id": evidence.id,
        "reference_number": evidence.reference_number,

        "method": "METADATA_TOKEN_SIMILARITY_BASELINE",

        "warning": (
            "This score is only a preliminary metadata similarity "
            "signal. It is not video analysis, identity verification, "
            "proof of involvement, or an automatic FIR match."
        ),

        "total_candidates": len(results),

        "items": results[:limit],
    }


# =========================================================
# 3. CREATE EVIDENCE ACCESS REQUEST
# =========================================================

@router.post(
    "/requests",
    status_code=201,
)
def create_evidence_request(
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_member(current_user)

    try:

        evidence_id = int(
            data.get("evidence_id")
        )

        candidate_fir_id = int(
            data.get("candidate_fir_id")
        )

    except (TypeError, ValueError):

        raise HTTPException(
            status_code=422,
            detail="Valid evidence_id and candidate_fir_id are required.",
        )

    message = str(
        data.get("request_message") or ""
    ).strip()

    if not message:

        raise HTTPException(
            status_code=422,
            detail="Request explanation is required.",
        )

    if len(message) > 4000:

        raise HTTPException(
            status_code=422,
            detail="Request explanation is too long.",
        )

    evidence = get_evidence_or_404(
        db,
        evidence_id,
    )

    fir = (
        db.query(FIR)
        .filter(
            FIR.id == candidate_fir_id
        )
        .first()
    )

    if fir is None:

        raise HTTPException(
            status_code=404,
            detail="Candidate FIR not found.",
        )

    # Requesting station must own the candidate FIR.

    if fir.station_id != current_user.station_id:

        raise HTTPException(
            status_code=403,
            detail=(
                "Only an officer from the candidate FIR station "
                "can request this evidence."
            ),
        )

    # Evidence must belong to another station.

    if evidence.custodian_station_id == current_user.station_id:

        raise HTTPException(
            status_code=400,
            detail="Evidence already belongs to your station.",
        )

    if evidence.fir_id is not None:

        raise HTTPException(
            status_code=409,
            detail="Evidence is already linked to an FIR.",
        )

    if enum_value(evidence.link_status) not in {
        "UNLINKED",
        "SUGGESTED",
    }:

        raise HTTPException(
            status_code=409,
            detail="Evidence is not available for a new request.",
        )

    # Server recalculates similarity.
    # Client-submitted scores are never trusted.

    similarity = calculate_metadata_similarity(
        evidence,
        fir,
    )

    if similarity["score"] <= 0:

        raise HTTPException(
            status_code=400,
            detail=(
                "No matching metadata terms were found. "
                "Provide additional evidence description before requesting."
            ),
        )

    existing = (
        db.query(CoordinationRequest)
        .filter(
            CoordinationRequest.request_type == "EVIDENCE",
            CoordinationRequest.evidence_id == evidence.id,
            CoordinationRequest.fir_id == fir.id,
            CoordinationRequest.status.in_([
                "PENDING",
                "APPROVED",
            ]),
        )
        .first()
    )

    if existing:

        raise HTTPException(
            status_code=409,
            detail=(
                "An active request already exists for this evidence and FIR."
            ),
        )

    item = CoordinationRequest(
        request_type="EVIDENCE",

        fir_id=fir.id,

        evidence_id=evidence.id,

        from_station_id=current_user.station_id,

        to_station_id=evidence.custodian_station_id,

        requested_by=current_user.id,

        request_message=(
            f"{message}\n\n"
            f"Metadata similarity score: {similarity['score']}%.\n"
            f"Common terms: {', '.join(similarity['matched_terms'])}.\n"
            "This score is only a review lead and is not proof."
        ),

        status="PENDING",
    )

    try:

        db.add(item)
        db.flush()

        evidence.link_status = "SUGGESTED"

        db.add(
            CoordinationAuditLog(
                request_id=item.id,
                action="EVIDENCE_REQUEST_CREATED",
                performed_by=current_user.id,
                details=(
                    f"Evidence {evidence.reference_number} "
                    f"requested for FIR {fir.fir_number}. "
                    f"Similarity: {similarity['score']}%."
                ),
            )
        )

        create_audit_log(
            db=db,
            action="EVIDENCE_ACCESS_REQUESTED",
            user_id=current_user.id,
            entity_type="EVIDENCE",
            entity_id=evidence.id,
            description=(
                f"Evidence access requested for FIR {fir.fir_number}."
            ),
            request=request,
        )

        notify_station_users(
            db=db,
            station_id=evidence.custodian_station_id,
            notification_type="EVIDENCE_ACCESS_REQUEST",
            title="New Evidence Access Request",
            message=(
                f"Station {current_user.station_id} requested "
                f"evidence {evidence.reference_number}."
            ),
            created_by=current_user.id,
            related_entity_type="COORDINATION_REQUEST",
            related_entity_id=item.id,
            priority="HIGH",
            roles={"STATION_OFFICER"},
        )

        db.commit()
        db.refresh(item)

        return {
            "message": "Evidence access request submitted.",
            "request_id": item.id,
            "status": enum_value(item.status),
            "candidate_score": similarity["score"],
            "review_station_id": item.to_station_id,
        }

    except Exception:

        db.rollback()
        raise


# =========================================================
# 4. CHIEF OFFICER APPROVAL / REJECTION
# =========================================================

@router.post(
    "/requests/{request_id}/decision",
)
def decide_evidence_request(
    request_id: int,
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_chief_officer(current_user)

    decision = str(
        data.get("decision", "")
    ).upper().strip()

    if decision not in {
        "APPROVE",
        "REJECT",
    }:

        raise HTTPException(
            status_code=422,
            detail="Decision must be APPROVE or REJECT.",
        )

    decision_message = str(
        data.get("decision_message") or ""
    ).strip()

    if len(decision_message) > 4000:

        raise HTTPException(
            status_code=422,
            detail="Decision message is too long.",
        )

    item = get_coordination_request_or_404(
        db,
        request_id,
    )

    if enum_value(item.status) != "PENDING":

        raise HTTPException(
            status_code=409,
            detail="This request has already been reviewed.",
        )

    # Only custodian station Chief Officer can review.

    if current_user.station_id != item.to_station_id:

        raise HTTPException(
            status_code=403,
            detail=(
                "Only the custodian station Chief Officer "
                "can approve or reject this request."
            ),
        )

    if current_user.id == item.requested_by:

        raise HTTPException(
            status_code=403,
            detail="The requester cannot approve their own request.",
        )

    evidence = item.evidence

    if evidence is None:

        raise HTTPException(
            status_code=404,
            detail="Evidence record is unavailable.",
        )

    if evidence.custodian_station_id != current_user.station_id:

        raise HTTPException(
            status_code=409,
            detail="Evidence custody has changed.",
        )

    try:

        if decision == "APPROVE":

            item.status = "APPROVED"

            action = "EVIDENCE_REQUEST_APPROVED"

        else:

            item.status = "REJECTED"

            action = "EVIDENCE_REQUEST_REJECTED"

            # Do not leave evidence marked as suggested
            # when no other active request exists.

            other_active_request = (
                db.query(CoordinationRequest)
                .filter(
                    CoordinationRequest.evidence_id == evidence.id,
                    CoordinationRequest.id != item.id,
                    CoordinationRequest.request_type == "EVIDENCE",
                    CoordinationRequest.status == "PENDING",
                )
                .first()
            )

            if other_active_request is None:
                evidence.link_status = "UNLINKED"

        item.reviewed_by = current_user.id

        item.reviewed_at = datetime.now()

        item.decision_message = (
            decision_message or None
        )

        db.add(
            CoordinationAuditLog(
                request_id=item.id,
                action=action,
                performed_by=current_user.id,
                details=(
                    decision_message
                    or f"Evidence request {decision.lower()}."
                ),
            )
        )

        create_audit_log(
            db=db,
            action=action,
            user_id=current_user.id,
            entity_type="COORDINATION_REQUEST",
            entity_id=item.id,
            description=(
                f"Evidence request {item.id} {decision.lower()}."
            ),
            request=request,
        )

        create_notification(
            db=db,
            recipient_user_id=item.requested_by,
            notification_type="EVIDENCE_ACCESS_DECISION",
            title=(
                "Evidence Request Approved"
                if decision == "APPROVE"
                else "Evidence Request Rejected"
            ),
            message=(
                decision_message
                or f"Your evidence request was {decision.lower()}."
            ),
            station_id=item.from_station_id,
            created_by=current_user.id,
            related_entity_type="COORDINATION_REQUEST",
            related_entity_id=item.id,
            priority="HIGH",
        )

        db.commit()
        db.refresh(item)

        return {
            "message": (
                "Evidence request approved."
                if decision == "APPROVE"
                else "Evidence request rejected."
            ),
            "request_id": item.id,
            "status": enum_value(item.status),
        }

    except Exception:

        db.rollback()
        raise


# =========================================================
# 5. REQUESTING STATION CHIEF OFFICER DOWNLOAD
# =========================================================

@router.get(
    "/requests/{request_id}/download",
)
def download_shared_evidence(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_chief_officer(current_user)

    item = get_coordination_request_or_404(
        db,
        request_id,
    )

    if enum_value(item.status) != "APPROVED":

        raise HTTPException(
            status_code=403,
            detail="Evidence download requires an approved request.",
        )

    # Only requesting station Chief Officer can download.

    if current_user.station_id != item.from_station_id:

        raise HTTPException(
            status_code=403,
            detail=(
                "Only the requesting station Chief Officer "
                "can access approved shared evidence."
            ),
        )

    evidence = item.evidence

    if evidence is None:

        raise HTTPException(
            status_code=404,
            detail="Evidence record is unavailable.",
        )

    if evidence.custodian_station_id != item.to_station_id:

        raise HTTPException(
            status_code=409,
            detail="Evidence custody does not match the request.",
        )

    file_path = validate_evidence_file(
        evidence
    )

    actual_hash = verify_file_hash(
        file_path,
        evidence.file_hash,
    )

    try:

        create_audit_log(
            db=db,
            action="SHARED_EVIDENCE_DOWNLOADED",
            user_id=current_user.id,
            entity_type="EVIDENCE",
            entity_id=evidence.id,
            description=(
                f"Evidence downloaded through approved request "
                f"{item.id}; SHA-256 verified."
            ),
            request=request,
        )

        db.add(
            CoordinationAuditLog(
                request_id=item.id,
                action="EVIDENCE_DOWNLOADED",
                performed_by=current_user.id,
                details="SHA-256 integrity verified.",
            )
        )

        db.commit()

    except Exception:

        db.rollback()
        raise

    return FileResponse(
        path=str(file_path),
        filename=evidence.original_filename,
        media_type=(
            evidence.mime_type
            or "application/octet-stream"
        ),
        headers={
            "X-Evidence-SHA256": actual_hash,
            "X-Integrity-Verified": "true",
        },
    )


# =========================================================
# 6. CONFIRM FIR LINK
# =========================================================

@router.post(
    "/requests/{request_id}/confirm-link",
)
def confirm_evidence_fir_link(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_chief_officer(current_user)

    item = get_coordination_request_or_404(
        db,
        request_id,
    )

    if enum_value(item.status) != "APPROVED":

        raise HTTPException(
            status_code=409,
            detail="Evidence access request must be approved first.",
        )

    # Only requesting station Chief Officer can verify the FIR link.

    if current_user.station_id != item.from_station_id:

        raise HTTPException(
            status_code=403,
            detail=(
                "Only the requesting station Chief Officer "
                "can verify the FIR link."
            ),
        )

    evidence = item.evidence

    if evidence is None:

        raise HTTPException(
            status_code=404,
            detail="Evidence not found.",
        )

    if evidence.fir_id is not None:

        raise HTTPException(
            status_code=409,
            detail="Evidence is already linked to an FIR.",
        )

    if evidence.custodian_station_id != item.to_station_id:

        raise HTTPException(
            status_code=409,
            detail="Evidence custody mismatch.",
        )

    # Ensure the target FIR still belongs to the requesting station.

    fir = (
        db.query(FIR)
        .filter(
            FIR.id == item.fir_id
        )
        .first()
    )

    if fir is None:

        raise HTTPException(
            status_code=404,
            detail="Candidate FIR is unavailable.",
        )

    if fir.station_id != item.from_station_id:

        raise HTTPException(
            status_code=409,
            detail="Candidate FIR station does not match the request.",
        )

    try:

        evidence.fir_id = item.fir_id

        evidence.link_status = "VERIFIED"

        db.add(
            CoordinationAuditLog(
                request_id=item.id,
                action="EVIDENCE_FIR_LINK_VERIFIED",
                performed_by=current_user.id,
                details=(
                    f"Evidence {evidence.reference_number} "
                    f"verified against FIR ID {item.fir_id}."
                ),
            )
        )

        create_audit_log(
            db=db,
            action="EVIDENCE_FIR_LINK_VERIFIED",
            user_id=current_user.id,
            entity_type="EVIDENCE",
            entity_id=evidence.id,
            description=(
                f"Evidence linked to FIR ID {item.fir_id} "
                "after Chief Officer verification."
            ),
            request=request,
        )

        db.commit()

        return {
            "message": "Evidence FIR link verified successfully.",
            "evidence_id": evidence.id,
            "fir_id": evidence.fir_id,
            "link_status": enum_value(evidence.link_status),
        }

    except Exception:

        db.rollback()
        raise
