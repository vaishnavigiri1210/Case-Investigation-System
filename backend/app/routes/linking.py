
from datetime import datetime, timezone
import json

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)
from sqlalchemy.orm import Session

from backend.app.database import get_db

from backend.app.models.fir import FIR
from backend.app.models.case_link import CaseLink
from backend.app.models.case_link_review import CaseLinkReviewHistory

from backend.app.schemas.linking import (
    CaseComparisonRequest,
    CaseLinkReview,
)

from backend.app.security.authentication import get_current_user

from backend.app.services.linking_service import (
    compare_firs,
    generate_candidate_links,
)

from backend.app.services.audit_service import create_audit_log


router = APIRouter(
    prefix="/api/linking",
    tags=["Case Linking"],
)


# =========================================================
# CONSTANTS
# =========================================================

FINAL_STATUSES = {
    "ACCEPTED",
    "REJECTED",
}

REVIEWABLE_STATUSES = {
    "PENDING",
    "NEEDS_MORE_INFORMATION",
}

ALLOWED_REVIEW_STATUSES = {
    "ACCEPTED",
    "REJECTED",
    "NEEDS_MORE_INFORMATION",
}


# =========================================================
# COMMON HELPERS
# =========================================================

def get_role(user):
    role = getattr(user, "role", None)

    if hasattr(role, "value"):
        role = role.value

    return str(role).upper() if role is not None else ""


def normalize_status(value):
    if hasattr(value, "value"):
        value = value.value

    return str(value).upper() if value is not None else ""


def can_access_fir(user, fir: FIR) -> bool:
    """
    ADMIN can access all FIRs.
    Other users can access FIRs belonging to their station.
    """

    if get_role(user) == "ADMIN":
        return True

    user_station_id = getattr(user, "station_id", None)

    return (
        user_station_id is not None
        and user_station_id == fir.station_id
    )


def require_link_access(user, fir_1, fir_2):
    """
    A user must belong to at least one of the linked FIR stations.
    ADMIN can access all links.
    """

    if (
        not can_access_fir(user, fir_1)
        and not can_access_fir(user, fir_2)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this case link.",
        )


def parse_json_field(value):
    """
    Converts JSON database fields into Python objects.
    """

    if value is None:
        return None

    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return value

    return value


def get_link_with_firs(
    db: Session,
    link_id: int,
    lock: bool = False,
):
    """
    Fetches a case link and its two FIR records.
    Optional row locking prevents simultaneous review updates.
    """

    query = db.query(CaseLink).filter(
        CaseLink.id == link_id
    )

    if lock:
        query = query.with_for_update()

    link = query.first()

    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case link not found.",
        )

    fir_1 = (
        db.query(FIR)
        .filter(FIR.id == link.fir_id_1)
        .first()
    )

    fir_2 = (
        db.query(FIR)
        .filter(FIR.id == link.fir_id_2)
        .first()
    )

    if not fir_1 or not fir_2:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both linked FIR records were not found.",
        )

    return link, fir_1, fir_2


# =========================================================
# 1. COMPARE TWO FIRs
# =========================================================

@router.post("/compare")
def compare_two_firs(
    payload: CaseComparisonRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Compares two FIRs using the existing mathematical
    comparison service.
    """

    if payload.fir_id_1 == payload.fir_id_2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot compare an FIR with itself.",
        )

    fir_1 = (
        db.query(FIR)
        .filter(FIR.id == payload.fir_id_1)
        .first()
    )

    fir_2 = (
        db.query(FIR)
        .filter(FIR.id == payload.fir_id_2)
        .first()
    )

    if not fir_1 or not fir_2:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both FIR records were not found.",
        )

    require_link_access(
        current_user,
        fir_1,
        fir_2,
    )

    try:
        return compare_firs(
            db,
            payload.fir_id_1,
            payload.fir_id_2,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


# =========================================================
# 2. GENERATE CROSS-STATION CANDIDATES
# =========================================================

@router.post("/generate/{fir_id}")
def generate_links(
    fir_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Generates cross-station candidate links.

    Existing linking_service handles:
    - Source FIR validation
    - Station authorization
    - Other-station FIR selection
    - Duplicate prevention
    - Mathematical comparison
    - Candidate creation with PENDING status
    """

    try:
        links = generate_candidate_links(
            db,
            fir_id,
            current_user,
        )

        if links:
            create_audit_log(
                db=db,
                action="CASE_LINK_CANDIDATES_GENERATED",
                user_id=current_user.id,
                entity_type="FIR",
                entity_id=fir_id,
                description=(
                    f"Generated {len(links)} cross-station "
                    f"case-link candidate(s) for FIR ID {fir_id}."
                ),
                request=request,
            )

            db.commit()

        return {
            "message": "Candidate generation completed.",
            "total_created": len(links),
            "items": [
                {
                    "id": link.id,
                    "fir_id_1": link.fir_id_1,
                    "fir_id_2": link.fir_id_2,
                    "math_score": link.math_score,
                    "ml_score": link.ml_score,
                    "ml_model_version": link.ml_model_version,
                    "review_status": normalize_status(
                        link.review_status
                    ),
                }
                for link in links
            ],
        }

    except ValueError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    except PermissionError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# 3. GET ALL CASE LINKS
# =========================================================

@router.get("/links")
def get_case_links(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    ADMIN sees all links.
    Other users see links connected to their station.
    """

    query = (
        db.query(CaseLink)
        .order_by(CaseLink.created_at.desc())
    )

    if get_role(current_user) != "ADMIN":

        station_id = getattr(
            current_user,
            "station_id",
            None,
        )

        if station_id is None:
            return {
                "total": 0,
                "items": [],
            }

        query = (
            query
            .join(
                FIR,
                (
                    (FIR.id == CaseLink.fir_id_1)
                    | (FIR.id == CaseLink.fir_id_2)
                ),
            )
            .filter(FIR.station_id == station_id)
            .distinct()
        )

    links = query.all()

    items = []

    for link in links:

        fir_1 = (
            db.query(FIR)
            .filter(FIR.id == link.fir_id_1)
            .first()
        )

        fir_2 = (
            db.query(FIR)
            .filter(FIR.id == link.fir_id_2)
            .first()
        )

        if not fir_1 or not fir_2:
            continue

        items.append({
            "id": link.id,

            "fir_id_1": link.fir_id_1,
            "fir_id_2": link.fir_id_2,

            "fir_number_1": getattr(
                fir_1,
                "fir_number",
                None,
            ),

            "fir_number_2": getattr(
                fir_2,
                "fir_number",
                None,
            ),

            "station_id_1": fir_1.station_id,
            "station_id_2": fir_2.station_id,

            "math_score": link.math_score,
            "ml_score": link.ml_score,
            "final_review_score": link.final_review_score,

            "matched_attributes": parse_json_field(
                link.matched_attributes
            ),

            "different_attributes": parse_json_field(
                link.different_attributes
            ),

            "missing_attributes": parse_json_field(
                link.missing_attributes
            ),

            "explanation": parse_json_field(
                link.explanation
            ),

            "ml_model_version": link.ml_model_version,

            "review_status": normalize_status(
                link.review_status
            ),

            "review_remarks": link.review_remarks,

            "created_at": link.created_at,

            "updated_at": getattr(
                link,
                "updated_at",
                None,
            ),

            "reviewed_by": getattr(
                link,
                "reviewed_by",
                None,
            ),

            "reviewed_at": getattr(
                link,
                "reviewed_at",
                None,
            ),
        })

    return {
        "total": len(items),
        "items": items,
    }


# =========================================================
# 4. ACCEPT / REJECT / REQUEST MORE INFORMATION
# =========================================================

@router.patch("/links/{link_id}/review")
def review_case_link(
    link_id: int,
    payload: CaseLinkReview,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Updates the review status of a candidate link.

    Allowed decisions:
        ACCEPTED
        REJECTED
        NEEDS_MORE_INFORMATION

    ACCEPTED and REJECTED are final decisions.
    NEEDS_MORE_INFORMATION can be reviewed again.
    """

    # -----------------------------------------------------
    # Lock and fetch the link
    # -----------------------------------------------------

    try:
        link, fir_1, fir_2 = get_link_with_firs(
            db,
            link_id,
            lock=True,
        )

        require_link_access(
            current_user,
            fir_1,
            fir_2,
        )

        # -------------------------------------------------
        # Normalize statuses
        # -------------------------------------------------

        new_status = normalize_status(
            payload.review_status
        )

        old_status = normalize_status(
            link.review_status
        )

        # -------------------------------------------------
        # Validate new status
        # -------------------------------------------------

        if new_status not in ALLOWED_REVIEW_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Invalid review status. "
                    "Allowed values are ACCEPTED, REJECTED "
                    "and NEEDS_MORE_INFORMATION."
                ),
            )

        # -------------------------------------------------
        # Prevent repeated final decisions
        # -------------------------------------------------

        if old_status in FINAL_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"This case link is already {old_status}. "
                    "A final decision cannot be changed."
                ),
            )

        # -------------------------------------------------
        # Only pending or more-information links are reviewable
        # -------------------------------------------------

        if old_status not in REVIEWABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"This case link cannot be reviewed "
                    f"from status {old_status}."
                ),
            )

        # -------------------------------------------------
        # Validate remarks
        # -------------------------------------------------

        remarks = getattr(
            payload,
            "review_remarks",
            None,
        )

        if remarks is not None:
            remarks = remarks.strip()

        if (
            new_status in {
                "REJECTED",
                "NEEDS_MORE_INFORMATION",
            }
            and not remarks
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Remarks are required when rejecting "
                    "a link or requesting more information."
                ),
            )

        # -------------------------------------------------
        # Update case link
        # -------------------------------------------------

        reviewed_time = datetime.now(timezone.utc)

        link.review_status = new_status
        link.review_remarks = remarks

        if hasattr(link, "reviewed_by"):
            link.reviewed_by = current_user.id

        if hasattr(link, "reviewed_at"):
            link.reviewed_at = reviewed_time

        # -------------------------------------------------
        # Create review history
        # -------------------------------------------------

        history = CaseLinkReviewHistory(
            case_link_id=link.id,
            previous_status=old_status,
            new_status=new_status,
            review_remarks=remarks,
            reviewed_by=current_user.id,
            reviewed_at=reviewed_time,
        )

        db.add(history)

        # -------------------------------------------------
        # Create audit log
        # -------------------------------------------------

        create_audit_log(
            db=db,
            action="CASE_LINK_REVIEWED",
            user_id=current_user.id,
            entity_type="CASE_LINK",
            entity_id=link.id,
            description=(
                f"Case link ID {link.id} reviewed. "
                f"Status changed from {old_status} "
                f"to {new_status}."
            ),
            request=request,
        )

        # -------------------------------------------------
        # Commit all review changes
        # -------------------------------------------------

        db.commit()
        db.refresh(link)

        return {
            "message": "Case link review saved successfully.",
            "id": link.id,
            "previous_status": old_status,
            "review_status": normalize_status(
                link.review_status
            ),
            "review_remarks": link.review_remarks,
            "reviewed_by": getattr(
                link,
                "reviewed_by",
                current_user.id,
            ),
            "reviewed_at": getattr(
                link,
                "reviewed_at",
                reviewed_time,
            ),
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# 5. CASE LINK REVIEW HISTORY
# =========================================================

@router.get("/links/{link_id}/history")
def get_case_link_history(
    link_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Returns the complete review history of a case link.
    """

    link, fir_1, fir_2 = get_link_with_firs(
        db,
        link_id,
    )

    require_link_access(
        current_user,
        fir_1,
        fir_2,
    )

    history_records = (
        db.query(CaseLinkReviewHistory)
        .filter(
            CaseLinkReviewHistory.case_link_id == link.id
        )
        .order_by(
            CaseLinkReviewHistory.reviewed_at.desc()
        )
        .all()
    )

    return {
        "total": len(history_records),

        "items": [
            {
                "id": record.id,

                "case_link_id": record.case_link_id,

                "previous_status": normalize_status(
                    record.previous_status
                ),

                "new_status": normalize_status(
                    record.new_status
                ),

                "review_remarks": record.review_remarks,

                "reviewed_by": record.reviewed_by,

                "reviewed_at": record.reviewed_at,
            }

            for record in history_records
        ],
    }
