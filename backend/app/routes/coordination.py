
import hashlib
from datetime import datetime
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user

from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.models.fir import FIR
from backend.app.models.evidence import Evidence

from backend.app.models.coordination import (
    CoordinationRequest,
    CoordinationAuditLog,
)

from backend.app.services.audit_service import create_audit_log

from backend.app.services.notification_service import (
    create_notification,
    notify_station_users,
)


router = APIRouter(
    prefix="/api/coordination",
    tags=["Cross-Station Coordination"],
)


UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "uploads"
    / "evidence"
).resolve()


# =========================================================
# COMMON HELPERS
# =========================================================

def add_audit(
    db: Session,
    request_id: int,
    action: str,
    user_id: int,
    details: str | None = None,
):
    db.add(
        CoordinationAuditLog(
            request_id=request_id,
            action=action,
            performed_by=user_id,
            details=details,
        )
    )


def require_station_user(current_user: User):
    if current_user.role not in {
        "ADMIN",
        "STATION_OFFICER",
        "INVESTIGATOR",
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized for coordination.",
        )


def require_evidence_user(current_user: User):
    """
    ADMIN is completely excluded from evidence coordination.
    """

    if current_user.role not in {
        "STATION_OFFICER",
        "INVESTIGATOR",
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators cannot access evidence coordination.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a police station.",
        )


def require_chief_officer(current_user: User):
    if current_user.role != "STATION_OFFICER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a Chief Officer can perform this action.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a police station.",
        )


def get_request_or_404(
    db: Session,
    request_id: int,
):
    item = (
        db.query(CoordinationRequest)
        .options(
            joinedload(CoordinationRequest.fir),
            joinedload(CoordinationRequest.evidence),
            joinedload(CoordinationRequest.from_station),
            joinedload(CoordinationRequest.to_station),
            joinedload(CoordinationRequest.requester),
            joinedload(CoordinationRequest.reviewer),
            joinedload(
                CoordinationRequest.audit_logs
            ).joinedload(
                CoordinationAuditLog.performer
            ),
        )
        .filter(
            CoordinationRequest.id == request_id
        )
        .first()
    )

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coordination request not found.",
        )

    return item


def check_request_visibility(
    item: CoordinationRequest,
    current_user: User,
):
    """
    ADMIN can never view an EVIDENCE request.

    INVESTIGATOR:
        Can view only their own outgoing evidence request
        while it is not approved.

    STATION_OFFICER:
        Can view requests involving their station.
    """

    if item.request_type == "EVIDENCE":
        require_evidence_user(current_user)

        if current_user.role == "INVESTIGATOR":

            if (
                item.from_station_id != current_user.station_id
                or item.requested_by != current_user.id
                or item.status == "APPROVED"
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This evidence request is not available to your account.",
                )

            return

        if current_user.station_id not in {
            item.from_station_id,
            item.to_station_id,
        }:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this evidence request.",
            )

        return

    if current_user.role == "ADMIN":
        return

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a station.",
        )

    if current_user.station_id not in {
        item.from_station_id,
        item.to_station_id,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access this coordination request.",
        )


def request_to_dict(item: CoordinationRequest):

    evidence = item.evidence

    return {
        "id": item.id,
        "request_type": item.request_type,

        # For EVIDENCE requests this is the
        # ML-suggested candidate FIR, not proof of a link.
        "fir_id": item.fir_id,

        "fir_number": (
            item.fir.fir_number
            if item.fir else None
        ),

        "fir_title": (
            item.fir.title
            if item.fir else None
        ),

        "evidence_id": item.evidence_id,

        "evidence_title": (
            evidence.evidence_title
            if evidence else None
        ),

        "evidence_reference": (
            getattr(evidence, "reference_number", None)
            if evidence else None
        ),

        "evidence_custodian_station_id": (
            getattr(evidence, "custodian_station_id", None)
            if evidence else None
        ),

        "evidence_link_status": (
            getattr(evidence, "link_status", None)
            if evidence else None
        ),

        "evidence_actual_fir_id": (
            evidence.fir_id
            if evidence else None
        ),

        "from_station_id": item.from_station_id,

        "from_station": (
            item.from_station.station_name
            if item.from_station else None
        ),

        "to_station_id": item.to_station_id,

        "to_station": (
            item.to_station.station_name
            if item.to_station else None
        ),

        "requested_by": item.requested_by,

        "requester_name": (
            item.requester.full_name
            if item.requester else None
        ),

        "reviewed_by": item.reviewed_by,

        "reviewer_name": (
            item.reviewer.full_name
            if item.reviewer else None
        ),

        "request_message": item.request_message,
        "decision_message": item.decision_message,
        "status": item.status,

        "created_at": (
            item.created_at.isoformat()
            if item.created_at else None
        ),

        "reviewed_at": (
            item.reviewed_at.isoformat()
            if item.reviewed_at else None
        ),

        "audit_history": [
            {
                "id": log.id,
                "action": log.action,
                "performed_by": log.performed_by,

                "performer_name": (
                    log.performer.full_name
                    if log.performer else None
                ),

                "details": log.details,

                "created_at": (
                    log.created_at.isoformat()
                    if log.created_at else None
                ),
            }
            for log in item.audit_logs
        ],
    }


def verify_evidence_file(evidence: Evidence):

    if not evidence.file_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence hash is missing. Integrity cannot be verified.",
        )

    file_path = Path(evidence.file_path).resolve()

    try:
        file_path.relative_to(UPLOAD_DIR)

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evidence file path is outside the authorized storage directory.",
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence file is unavailable on the server.",
        )

    digest = hashlib.sha256()

    try:
        with file_path.open("rb") as file:

            for chunk in iter(
                lambda: file.read(1024 * 1024),
                b"",
            ):
                digest.update(chunk)

    except OSError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to read evidence file.",
        )

    actual_hash = digest.hexdigest()
    expected_hash = evidence.file_hash.lower().strip()

    if actual_hash != expected_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence integrity verification failed. Download blocked.",
        )

    return file_path, actual_hash


# =========================================================
# STATION OPTIONS
# =========================================================

@router.get("/stations")
def get_coordination_stations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_user(current_user)

    query = db.query(Station).filter(
        Station.is_active.is_(True)
    )

    if current_user.role != "ADMIN":

        if current_user.station_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is not assigned to a station.",
            )

        query = query.filter(
            Station.id != current_user.station_id
        )

    stations = query.order_by(
        Station.station_name.asc()
    ).all()

    return {
        "items": [
            {
                "id": station.id,
                "station_code": station.station_code,
                "station_name": station.station_name,
                "district": station.district,
                "state": station.state,
            }
            for station in stations
        ]
    }


# =========================================================
# CREATE COORDINATION REQUEST
# =========================================================

@router.post(
    "/requests",
    status_code=status.HTTP_201_CREATED,
)
def create_coordination_request(
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_user(current_user)

    request_type = str(
        data.get("request_type", "")
    ).upper().strip()

    if request_type not in {
        "REFERRAL",
        "TRANSFER",
        "EVIDENCE",
    }:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid request type.",
        )

    if request_type == "EVIDENCE":
        require_evidence_user(current_user)

    try:
        fir_id = int(data.get("fir_id"))
        to_station_id = int(data.get("to_station_id"))

    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Valid FIR ID and destination station ID are required.",
        )

    evidence_id = data.get("evidence_id")

    if evidence_id is not None:
        try:
            evidence_id = int(evidence_id)

        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid evidence ID.",
            )

    message = str(
        data.get("request_message") or ""
    ).strip()

    if not message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Request explanation is required.",
        )

    if len(message) > 5000:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Request explanation is too long.",
        )

    # -----------------------------------------------------
    # SOURCE STATION
    # -----------------------------------------------------

    if request_type == "EVIDENCE":

        # Investigator / Chief Officer requesting evidence.
        from_station_id = current_user.station_id

    elif current_user.role == "ADMIN":

        try:
            from_station_id = int(
                data.get("from_station_id")
            )

        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="ADMIN must provide a source station ID.",
            )

    else:

        if current_user.station_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account has no assigned station.",
            )

        from_station_id = current_user.station_id

    if from_station_id == to_station_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source and destination stations must be different.",
        )

    # -----------------------------------------------------
    # FIR VALIDATION
    # -----------------------------------------------------

    fir = (
        db.query(FIR)
        .filter(FIR.id == fir_id)
        .with_for_update()
        .first()
    )

    if fir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found.",
        )

    # REFERRAL / TRANSFER:
    # FIR must belong to the source station.
    #
    # EVIDENCE:
    # FIR is only the candidate FIR selected by ML/reviewer.
    # The evidence itself may still have fir_id = NULL.

    if (
        request_type != "EVIDENCE"
        and fir.station_id != from_station_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="FIR does not belong to the selected source station.",
        )

    # -----------------------------------------------------
    # STATION VALIDATION
    # -----------------------------------------------------

    source = (
        db.query(Station)
        .filter(
            Station.id == from_station_id,
            Station.is_active.is_(True),
        )
        .first()
    )

    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source station not found or inactive.",
        )

    destination = (
        db.query(Station)
        .filter(
            Station.id == to_station_id,
            Station.is_active.is_(True),
        )
        .first()
    )

    if destination is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Destination station not found or inactive.",
        )

    # -----------------------------------------------------
    # EVIDENCE VALIDATION
    # -----------------------------------------------------

    evidence = None

    if request_type == "EVIDENCE":

        if fir.station_id != current_user.station_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "The candidate FIR must belong to your requesting station."
                ),
            )

        if evidence_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Evidence ID is required for evidence sharing.",
            )

        evidence = (
            db.query(Evidence)
            .filter(Evidence.id == evidence_id)
            .with_for_update()
            .first()
        )

        if evidence is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found.",
            )

        custodian_station_id = getattr(
            evidence,
            "custodian_station_id",
            None,
        )

        if custodian_station_id is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Evidence custody station is not configured.",
            )

        # Destination must be the actual holding station.
        if custodian_station_id != to_station_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The selected destination station does not hold this evidence.",
            )

        if custodian_station_id == current_user.station_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Your station already holds this evidence.",
            )

        # IMPORTANT:
        # Evidence may be unlinked (fir_id NULL).
        # The request FIR is an ML candidate, not a confirmed link.
        #
        # If evidence already has a different verified FIR,
        # do not allow a request against another FIR.

        if (
            evidence.fir_id is not None
            and evidence.fir_id != fir_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Evidence is already linked to a different FIR. "
                    "A new candidate request cannot override that link."
                ),
            )

        link_status = getattr(
            evidence,
            "link_status",
            None,
        )

        if link_status == "REJECTED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This evidence link has been rejected and cannot be requested.",
            )

    elif evidence_id is not None:

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Evidence ID is only allowed for EVIDENCE requests.",
        )

    # -----------------------------------------------------
    # PREVENT DUPLICATE PENDING EVIDENCE REQUEST
    # -----------------------------------------------------

    if request_type == "EVIDENCE":

        existing_request = (
            db.query(CoordinationRequest)
            .filter(
                CoordinationRequest.request_type == "EVIDENCE",
                CoordinationRequest.evidence_id == evidence_id,
                CoordinationRequest.fir_id == fir_id,
                CoordinationRequest.from_station_id == from_station_id,
                CoordinationRequest.to_station_id == to_station_id,
                CoordinationRequest.status == "PENDING",
            )
            .first()
        )

        if existing_request:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pending request already exists for this evidence and candidate FIR.",
            )

    # -----------------------------------------------------
    # CREATE REQUEST
    # -----------------------------------------------------

    item = CoordinationRequest(
        request_type=request_type,
        fir_id=fir_id,
        evidence_id=evidence_id,
        from_station_id=from_station_id,
        to_station_id=to_station_id,
        requested_by=current_user.id,
        request_message=message,
        status="PENDING",
    )

    try:

        db.add(item)
        db.flush()

        add_audit(
            db,
            item.id,
            "REQUEST_CREATED",
            current_user.id,
            (
                f"{request_type} request created for "
                f"FIR {fir.fir_number}."
            ),
        )

        create_audit_log(
            db=db,
            action="COORDINATION_REQUEST_CREATED",
            user_id=current_user.id,
            entity_type="COORDINATION_REQUEST",
            entity_id=item.id,
            description=(
                f"{request_type} coordination request created "
                f"for FIR ID {fir.id}."
            ),
            request=request,
        )

        notify_station_users(
            db=db,
            station_id=to_station_id,
            notification_type=(
                "EVIDENCE_ACCESS_REQUEST"
                if request_type == "EVIDENCE"
                else "COORDINATION_REQUEST"
            ),
            title=(
                "New Evidence Access Request"
                if request_type == "EVIDENCE"
                else f"New {request_type.title()} Request"
            ),
            message=(
                f"Station {source.station_name} has requested "
                f"access to evidence "
                f"{evidence.reference_number} for candidate FIR "
                f"{fir.fir_number}."
                if request_type == "EVIDENCE"
                else (
                    f"A {request_type.lower()} request has been "
                    f"received for FIR {fir.fir_number}."
                )
            ),
            created_by=current_user.id,
            related_entity_type="COORDINATION_REQUEST",
            related_entity_id=item.id,
            priority=(
                "HIGH"
                if request_type == "TRANSFER"
                else "NORMAL"
            ),
            exclude_user_id=current_user.id,
            roles={"STATION_OFFICER"},
        )

        db.commit()
        db.refresh(item)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Coordination request submitted successfully.",
        "item": {
            "id": item.id,
            "status": item.status,
        },
    }


# =========================================================
# LIST COORDINATION REQUESTS
# =========================================================

@router.get("/requests")
def list_coordination_requests(
    status_filter: str | None = Query(default=None),
    request_type: str | None = Query(default=None),
    direction: str = Query(default="ALL"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_user(current_user)

    direction = direction.upper().strip()

    if direction not in {
        "ALL",
        "INCOMING",
        "OUTGOING",
    }:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid request direction.",
        )

    if (
        current_user.role == "ADMIN"
        and request_type
        and request_type.upper().strip() == "EVIDENCE"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators cannot access evidence requests.",
        )

    query = (
        db.query(CoordinationRequest)
        .options(
            joinedload(CoordinationRequest.fir),
            joinedload(CoordinationRequest.evidence),
            joinedload(CoordinationRequest.from_station),
            joinedload(CoordinationRequest.to_station),
            joinedload(CoordinationRequest.requester),
            joinedload(CoordinationRequest.reviewer),
            joinedload(
                CoordinationRequest.audit_logs
            ).joinedload(
                CoordinationAuditLog.performer
            ),
        )
    )

    # -----------------------------------------------------
    # ADMIN VISIBILITY
    # -----------------------------------------------------

    if current_user.role == "ADMIN":

        # Admin continues to use REFERRAL / TRANSFER.
        # Evidence requests are always excluded.

        query = query.filter(
            CoordinationRequest.request_type != "EVIDENCE"
        )

        if direction == "INCOMING":

            query = query.filter(
                CoordinationRequest.to_station_id
                == current_user.station_id
            )

        elif direction == "OUTGOING":

            query = query.filter(
                CoordinationRequest.from_station_id
                == current_user.station_id
            )

    else:

        if current_user.station_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is not assigned to a station.",
            )

        if direction == "INCOMING":

            query = query.filter(
                CoordinationRequest.to_station_id
                == current_user.station_id
            )

        elif direction == "OUTGOING":

            query = query.filter(
                CoordinationRequest.from_station_id
                == current_user.station_id
            )

        else:

            query = query.filter(
                or_(
                    CoordinationRequest.from_station_id
                    == current_user.station_id,

                    CoordinationRequest.to_station_id
                    == current_user.station_id,
                )
            )

        # INVESTIGATOR:
        # Only own outgoing evidence requests.
        # Approved evidence requests are hidden.

        if current_user.role == "INVESTIGATOR":

            investigator_evidence_filter = and_(
                CoordinationRequest.request_type == "EVIDENCE",

                CoordinationRequest.from_station_id
                == current_user.station_id,

                CoordinationRequest.requested_by
                == current_user.id,

                CoordinationRequest.status != "APPROVED",
            )

            query = query.filter(
                or_(
                    CoordinationRequest.request_type != "EVIDENCE",
                    investigator_evidence_filter,
                )
            )

    # -----------------------------------------------------
    # STATUS FILTER
    # -----------------------------------------------------

    if status_filter:

        status_filter = status_filter.upper().strip()

        if status_filter not in {
            "PENDING",
            "APPROVED",
            "REJECTED",
            "COMPLETED",
            "CANCELLED",
        }:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid status filter.",
            )

        query = query.filter(
            CoordinationRequest.status == status_filter
        )

    # -----------------------------------------------------
    # REQUEST TYPE FILTER
    # -----------------------------------------------------

    if request_type:

        request_type = request_type.upper().strip()

        if request_type not in {
            "REFERRAL",
            "TRANSFER",
            "EVIDENCE",
        }:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid request type filter.",
            )

        query = query.filter(
            CoordinationRequest.request_type == request_type
        )

    items = (
        query.order_by(
            CoordinationRequest.created_at.desc()
        )
        .limit(300)
        .all()
    )

    return {
        "total": len(items),
        "items": [
            request_to_dict(item)
            for item in items
        ],
    }


# =========================================================
# GET SINGLE COORDINATION REQUEST
# =========================================================

@router.get("/requests/{request_id}")
def get_coordination_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_user(current_user)

    item = get_request_or_404(
        db,
        request_id,
    )

    check_request_visibility(
        item,
        current_user,
    )

    return {
        "item": request_to_dict(item)
    }


# =========================================================
# APPROVE / REJECT REQUEST
# =========================================================

@router.post("/requests/{request_id}/decision")
def decide_coordination_request(
    request_id: int,
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_station_user(current_user)

    decision = str(
        data.get("decision", "")
    ).upper().strip()

    if decision not in {
        "APPROVE",
        "REJECT",
    }:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Decision must be APPROVE or REJECT.",
        )

    decision_message = str(
        data.get("decision_message") or ""
    ).strip()

    if len(decision_message) > 5000:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Decision message is too long.",
        )

    item = (
        db.query(CoordinationRequest)
        .filter(
            CoordinationRequest.id == request_id
        )
        .with_for_update()
        .first()
    )

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coordination request not found.",
        )

    # -----------------------------------------------------
    # EVIDENCE APPROVAL AUTHORIZATION
    # -----------------------------------------------------

    if item.request_type == "EVIDENCE":

        require_evidence_user(current_user)
        require_chief_officer(current_user)

        # Only the holding station Chief Officer can decide.
        if current_user.station_id != item.to_station_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Only the evidence-holding station Chief Officer "
                    "can review this request."
                ),
            )

    else:

        # Existing REFERRAL / TRANSFER authorization.

        if current_user.role != "ADMIN":

            if current_user.station_id != item.to_station_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the destination station can review this request.",
                )

            if current_user.role != "STATION_OFFICER":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only a destination station officer can review this request.",
                )

    if item.status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This request has already been reviewed.",
        )

    if current_user.id == item.requested_by:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The requester cannot review their own request.",
        )

    try:

        # -------------------------------------------------
        # APPROVE
        # -------------------------------------------------

        if decision == "APPROVE":

            # Revalidate evidence and custody at decision time.
            if item.request_type == "EVIDENCE":

                evidence = (
                    db.query(Evidence)
                    .filter(
                        Evidence.id == item.evidence_id
                    )
                    .with_for_update()
                    .first()
                )

                if evidence is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Evidence record no longer exists.",
                    )

                if (
                    evidence.custodian_station_id
                    != item.to_station_id
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Evidence custody station has changed.",
                    )

                if (
                    evidence.fir_id is not None
                    and evidence.fir_id != item.fir_id
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Evidence is now linked to a different FIR.",
                    )

                if evidence.link_status == "REJECTED":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This evidence candidate link has been rejected.",
                    )

                # IMPORTANT:
                # Approval grants access only.
                # It does NOT verify or modify the FIR link.
                # Evidence remains in its custodian station.

            item.status = "APPROVED"

            # Existing FIR transfer logic remains unchanged.
            if item.request_type == "TRANSFER":

                fir = (
                    db.query(FIR)
                    .filter(FIR.id == item.fir_id)
                    .with_for_update()
                    .first()
                )

                if fir is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Associated FIR not found.",
                    )

                if fir.station_id != item.from_station_id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="FIR station has changed since this request was created.",
                    )

                fir.station_id = item.to_station_id

                fir.assigned_to = None
                fir.assigned_by = None
                fir.assigned_at = None

                add_audit(
                    db,
                    item.id,
                    "FIR_TRANSFERRED",
                    current_user.id,
                    (
                        f"FIR {fir.fir_number} transferred from station "
                        f"{item.from_station_id} to station "
                        f"{item.to_station_id}."
                    ),
                )

            add_audit(
                db,
                item.id,
                "REQUEST_APPROVED",
                current_user.id,
                decision_message or "Request approved.",
            )

        # -------------------------------------------------
        # REJECT
        # -------------------------------------------------

        else:

            item.status = "REJECTED"

            add_audit(
                db,
                item.id,
                "REQUEST_REJECTED",
                current_user.id,
                decision_message or "Request rejected.",
            )

            # Rejecting access does not alter evidence custody
            # or automatically reject the ML candidate match.

        item.reviewed_by = current_user.id
        item.reviewed_at = datetime.now()
        item.decision_message = decision_message or None

        # -------------------------------------------------
        # MAIN AUDIT LOG
        # -------------------------------------------------

        audit_action = (
            "COORDINATION_REQUEST_APPROVED"
            if decision == "APPROVE"
            else "COORDINATION_REQUEST_REJECTED"
        )

        create_audit_log(
            db=db,
            action=audit_action,
            user_id=current_user.id,
            entity_type="COORDINATION_REQUEST",
            entity_id=item.id,
            description=(
                f"{item.request_type} coordination request "
                f"{item.status.lower()}."
            ),
            request=request,
        )

        # -------------------------------------------------
        # NOTIFY REQUESTER
        # -------------------------------------------------

        create_notification(
            db=db,
            recipient_user_id=item.requested_by,
            notification_type=(
                "EVIDENCE_ACCESS_DECISION"
                if item.request_type == "EVIDENCE"
                else "COORDINATION_DECISION"
            ),

            title=(
                "Evidence Access Approved"
                if item.request_type == "EVIDENCE"
                and decision == "APPROVE"

                else "Evidence Access Rejected"
                if item.request_type == "EVIDENCE"

                else "Coordination Request Approved"
                if decision == "APPROVE"

                else "Coordination Request Rejected"
            ),

            message=(
                decision_message
                or (
                    f"Your {item.request_type.lower()} request "
                    f"for FIR ID {item.fir_id} was "
                    f"{item.status.lower()}."
                )
            ),

            station_id=item.from_station_id,
            created_by=current_user.id,
            related_entity_type="COORDINATION_REQUEST",
            related_entity_id=item.id,

            priority=(
                "HIGH"
                if item.request_type == "TRANSFER"
                else "NORMAL"
            ),
        )

        # -------------------------------------------------
        # NOTIFY REQUESTING STATION CHIEF OFFICERS
        # -------------------------------------------------

        if item.request_type == "EVIDENCE":

            notify_station_users(
                db=db,
                station_id=item.from_station_id,
                notification_type="EVIDENCE_ACCESS_DECISION",

                title=(
                    "Shared Evidence Available"
                    if decision == "APPROVE"
                    else "Evidence Access Rejected"
                ),

                message=(
                    f"Evidence access for FIR ID {item.fir_id} "
                    f"was {item.status.lower()}."
                ),

                created_by=current_user.id,
                related_entity_type="COORDINATION_REQUEST",
                related_entity_id=item.id,
                priority="NORMAL",
                exclude_user_id=item.requested_by,
                roles={"STATION_OFFICER"},
            )

        # -------------------------------------------------
        # EXISTING FIR TRANSFER NOTIFICATION
        # -------------------------------------------------

        if (
            decision == "APPROVE"
            and item.request_type == "TRANSFER"
        ):

            notify_station_users(
                db=db,
                station_id=item.to_station_id,
                notification_type="FIR_TRANSFERRED",
                title="FIR Transferred to Your Station",

                message=(
                    f"FIR ID {item.fir_id} has been transferred "
                    f"to your station."
                ),

                created_by=current_user.id,
                related_entity_type="FIR",
                related_entity_id=item.fir_id,
                priority="HIGH",
                exclude_user_id=current_user.id,
                roles={"STATION_OFFICER"},
            )

        db.commit()
        db.refresh(item)

    except Exception:
        db.rollback()
        raise

    return {
        "message": (
            "Request approved successfully."
            if decision == "APPROVE"
            else "Request rejected successfully."
        ),
        "status": item.status,
    }


# =========================================================
# APPROVED EVIDENCE DOWNLOAD
# =========================================================

@router.get(
    "/requests/{request_id}/evidence-download"
)
def download_shared_evidence(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_evidence_user(current_user)
    require_chief_officer(current_user)

    item = (
        db.query(CoordinationRequest)
        .options(
            joinedload(CoordinationRequest.evidence),
        )
        .filter(
            CoordinationRequest.id == request_id
        )
        .first()
    )

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coordination request not found.",
        )

    if item.request_type != "EVIDENCE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This is not an evidence sharing request.",
        )

    if item.status != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evidence download requires an approved request.",
        )

    # Only requesting station Chief Officer.
    if current_user.station_id != item.from_station_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Only the requesting station Chief Officer "
                "can download shared evidence."
            ),
        )

    evidence = item.evidence

    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence record is unavailable.",
        )

    # Evidence can remain unlinked.
    # The request FIR is only a candidate FIR.
    if (
        evidence.fir_id is not None
        and evidence.fir_id != item.fir_id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence is now associated with a different FIR.",
        )

    if (
        evidence.custodian_station_id
        != item.to_station_id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence custody details do not match the approved request.",
        )

    # -----------------------------------------------------
    # SHA-256 INTEGRITY VERIFICATION
    # -----------------------------------------------------

    try:

        file_path, actual_hash = verify_evidence_file(
            evidence
        )

    except HTTPException as exc:

        if exc.status_code == status.HTTP_409_CONFLICT:

            try:

                add_audit(
                    db,
                    item.id,
                    "EVIDENCE_INTEGRITY_FAILED",
                    current_user.id,
                    (
                        f"SHA-256 verification failed for "
                        f"evidence ID {evidence.id}."
                    ),
                )

                create_audit_log(
                    db=db,
                    action="EVIDENCE_INTEGRITY_FAILED",
                    user_id=current_user.id,
                    entity_type="EVIDENCE",
                    entity_id=evidence.id,
                    description=(
                        f"Evidence integrity verification failed "
                        f"for coordination request ID {item.id}."
                    ),
                    request=request,
                )

                db.commit()

            except Exception:
                db.rollback()
                raise

        raise

    # -----------------------------------------------------
    # SUCCESSFUL DOWNLOAD AUDIT
    # -----------------------------------------------------

    try:

        add_audit(
            db,
            item.id,
            "EVIDENCE_DOWNLOADED",
            current_user.id,
            (
                f"Evidence ID {evidence.id} downloaded; "
                f"SHA-256 integrity verified."
            ),
        )

        create_audit_log(
            db=db,
            action="EVIDENCE_DOWNLOADED",
            user_id=current_user.id,
            entity_type="EVIDENCE",
            entity_id=evidence.id,
            description=(
                f"Evidence downloaded through coordination "
                f"request ID {item.id}; SHA-256 integrity verified."
            ),
            request=request,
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
