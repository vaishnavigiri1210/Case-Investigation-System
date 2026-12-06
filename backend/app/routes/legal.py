
from datetime import date, datetime
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status
)

from sqlalchemy import or_, text
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db

from backend.app.models.fir import FIR

from backend.app.models.legal_provision import (
    LegalProvision,
    FIRLegalSection
)

from backend.app.models.user import User

from backend.app.security.authentication import get_current_user

from backend.app.schemas.legal_provision import (
    FIRLegalSectionCreate,
    FIRLegalSectionReview
)


router = APIRouter(tags=["Legal Management"])


# =========================================================
# 1. ROLE MANAGEMENT
# =========================================================

ALLOWED_ROLES = {
    "ADMIN",
    "CHIEF_OFFICER",
    "STATION_OFFICER",
    "INVESTIGATOR"
}

ADD_ROLES = {
    "ADMIN",
    "CHIEF_OFFICER",
    "STATION_OFFICER",
    "INVESTIGATOR"
}

REVIEW_ROLES = {
    "ADMIN",
    "CHIEF_OFFICER",
    "STATION_OFFICER"
}


def role_name(user: User) -> str:

    value = getattr(user.role, "value", user.role)

    return str(value or "").upper().strip()


def check_allowed_role(user: User) -> str:

    role = role_name(user)

    if role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access Legal Management."
        )

    return role


def check_add_permission(user: User) -> str:

    role = check_allowed_role(user)

    if role not in ADD_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to add legal sections."
        )

    return role


def check_review_permission(user: User) -> str:

    role = check_allowed_role(user)

    if role not in REVIEW_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to approve or reject legal sections."
        )

    return role


# =========================================================
# 2. FIR ACCESS SCOPE
# =========================================================

def accessible_fir_query(
    db: Session,
    user: User
):

    role = check_allowed_role(user)

    query = db.query(FIR)

    # ADMIN: All FIRs.
    if role == "ADMIN":
        return query

    # CHIEF OFFICER: Own station FIRs.
    if role == "CHIEF_OFFICER":

        if user.station_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your Chief Officer account is not assigned to a police station."
            )

        return query.filter(
            FIR.station_id == user.station_id
        )

    # STATION OFFICER: Own station FIRs.
    if role == "STATION_OFFICER":

        if user.station_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is not assigned to a police station."
            )

        return query.filter(
            FIR.station_id == user.station_id
        )

    # INVESTIGATOR: Only assigned FIRs.
    if role == "INVESTIGATOR":

        return query.filter(
            FIR.assigned_to == user.id
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not authorized to access these FIR records."
    )


def get_accessible_fir(
    db: Session,
    fir_id: int,
    user: User
):

    fir = (
        accessible_fir_query(db, user)
        .filter(FIR.id == fir_id)
        .first()
    )

    if fir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found or access denied."
        )

    return fir


# =========================================================
# 3. SERIALIZATION
# =========================================================

def provision_dict(item: LegalProvision):

    return {
        "id": int(item.id),

        "act_name": item.act_name,

        "section_number": item.section_number,

        "section_title": item.section_title,

        "meaning": item.meaning,

        "punishment": item.punishment,

        "effective_from": (
            item.effective_from.isoformat()
            if item.effective_from else None
        ),

        "effective_until": (
            item.effective_until.isoformat()
            if item.effective_until else None
        ),

        "is_active": bool(item.is_active)
    }


def link_dict(link: FIRLegalSection):

    provision = link.legal_provision

    return {
        "id": int(link.id),

        "fir_id": int(link.fir_id),

        "legal_provision_id": int(link.legal_provision_id),

        "suggestion_source": str(
            getattr(
                link.suggestion_source,
                "value",
                link.suggestion_source
            )
        ),

        "review_status": str(
            getattr(
                link.review_status,
                "value",
                link.review_status
            )
        ),

        "is_applied": bool(link.is_applied),

        "reviewed_by": (
            int(link.reviewed_by)
            if link.reviewed_by is not None
            else None
        ),

        "reviewed_at": (
            link.reviewed_at.isoformat()
            if link.reviewed_at
            else None
        ),

        # Original remarks entered during proposal creation.
        "remarks": link.remarks,

        # Separate remarks entered during approval/rejection.
        "review_remarks": getattr(
            link,
            "review_remarks",
            None
        ),

        "created_at": (
            link.created_at.isoformat()
            if link.created_at
            else None
        ),

        "legal_provision": (
            provision_dict(provision)
            if provision else None
        )
    }


# =========================================================
# 4. CRIME TYPE MAPPING
# =========================================================

CRIME_TYPE_CODES = {
    "murder": "MURDER",
    "attempt to murder": "ATTEMPT_MURDER",
    "death by negligence": "NEGLIGENCE_DEATH",
    "theft": "THEFT",
    "snatching": "SNATCHING",
    "robbery": "ROBBERY",
    "dacoity": "DACOITY",
    "extortion": "EXTORTION",
    "kidnapping": "KIDNAPPING",
    "assault": "ASSAULT",
    "hurt": "HURT",
    "cheating": "CHEATING",
    "cybercrime": "CYBERCRIME",
}


# =========================================================
# 5. GET ACTIVE CRIME TYPES
# =========================================================

@router.get("/api/crime-types")
def get_crime_types(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    check_allowed_role(current_user)

    rows = db.execute(
        text("""
            SELECT
                id,
                crime_category,
                crime_type,
                description
            FROM crime_types
            WHERE is_active = 1
            ORDER BY id ASC
        """)
    ).mappings().all()

    items = []

    for row in rows:

        crime_name = str(row["crime_type"] or "").strip()

        code = CRIME_TYPE_CODES.get(
            crime_name.lower(),
            crime_name.upper().replace(" ", "_")
        )

        items.append({
            "id": int(row["id"]),
            "crime_category": row["crime_category"],
            "crime_type": crime_name,
            "code": code,
            "description": row["description"]
        })

    return {
        "total": len(items),
        "items": items
    }


# =========================================================
# 6. GET LEGAL PROVISIONS FOR A CRIME TYPE
# =========================================================

@router.get(
    "/api/crime-types/{crime_type_id}/legal-provisions"
)
def get_crime_type_legal_provisions(
    crime_type_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    check_allowed_role(current_user)

    crime_type = db.execute(
        text("""
            SELECT
                id,
                crime_type,
                crime_category
            FROM crime_types
            WHERE id = :crime_type_id
              AND is_active = 1
        """),
        {
            "crime_type_id": crime_type_id
        }
    ).mappings().first()

    if crime_type is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crime type not found."
        )

    rows = db.execute(
        text("""
            SELECT DISTINCT
                lp.id,
                lp.act_name,
                lp.section_number,
                lp.section_title,
                lp.meaning,
                lp.punishment,
                lp.effective_from,
                lp.effective_until

            FROM crime_type_legal_provisions AS ctp

            INNER JOIN legal_provisions AS lp
                ON lp.id = ctp.legal_provision_id

            WHERE ctp.crime_type_id = :crime_type_id
              AND ctp.is_active = 1
              AND lp.is_active = 1
              AND lp.effective_from <= CURRENT_DATE()
              AND (
                    lp.effective_until IS NULL
                    OR lp.effective_until >= CURRENT_DATE()
              )

            ORDER BY
                lp.act_name ASC,
                lp.section_number ASC
        """),
        {
            "crime_type_id": crime_type_id
        }
    ).mappings().all()

    items = []

    for row in rows:

        items.append({
            "id": int(row["id"]),

            "act_name": row["act_name"],

            "section_number": row["section_number"],

            "section_title": row["section_title"],

            "meaning": row["meaning"],

            "punishment": row["punishment"],

            "effective_from": (
                row["effective_from"].isoformat()
                if row["effective_from"] else None
            ),

            "effective_until": (
                row["effective_until"].isoformat()
                if row["effective_until"] else None
            )
        })

    return {
        "crime_type_id": int(crime_type["id"]),

        "crime_type": crime_type["crime_type"],

        "crime_category": crime_type["crime_category"],

        "total": len(items),

        "items": items
    }


# =========================================================
# 7. GET LEGAL PROVISIONS
# ALL AUTHORIZED ROLES CAN VIEW
# =========================================================

@router.get("/api/legal-provisions")
def list_legal_provisions(
    as_of: Optional[date] = Query(default=None),

    act: Optional[str] = Query(
        default=None,
        max_length=150
    ),

    search: Optional[str] = Query(
        default=None,
        max_length=150
    ),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user)
):

    check_allowed_role(current_user)

    effective_date = as_of or date.today()

    query = db.query(LegalProvision).filter(
        LegalProvision.is_active.is_(True),

        LegalProvision.effective_from <= effective_date,

        or_(
            LegalProvision.effective_until.is_(None),
            LegalProvision.effective_until >= effective_date
        )
    )

    if act and act.strip():

        query = query.filter(
            LegalProvision.act_name.ilike(
                f"%{act.strip()}%"
            )
        )

    if search and search.strip():

        term = f"%{search.strip()}%"

        query = query.filter(
            or_(
                LegalProvision.act_name.ilike(term),
                LegalProvision.section_number.ilike(term),
                LegalProvision.section_title.ilike(term),
                LegalProvision.meaning.ilike(term)
            )
        )

    rows = query.order_by(
        LegalProvision.act_name.asc(),
        LegalProvision.section_number.asc()
    ).all()

    return {
        "total": len(rows),

        "items": [
            provision_dict(row)
            for row in rows
        ]
    }


# =========================================================
# 8. GET LEGAL SECTIONS LINKED TO ONE FIR
# ALL FOUR AUTHORIZED ROLES
# =========================================================

@router.get("/api/firs/{fir_id}/legal-sections")
def list_fir_legal_sections(
    fir_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user)
):

    get_accessible_fir(
        db,
        fir_id,
        current_user
    )

    rows = (
        db.query(FIRLegalSection)
        .options(
            joinedload(FIRLegalSection.legal_provision)
        )
        .filter(
            FIRLegalSection.fir_id == fir_id
        )
        .order_by(
            FIRLegalSection.created_at.desc(),
            FIRLegalSection.id.desc()
        )
        .all()
    )

    return {
        "total": len(rows),

        "items": [
            link_dict(row)
            for row in rows
        ]
    }


# =========================================================
# 9. GET ALL PENDING LEGAL PROPOSALS
#
# ADMIN:
# All stations.
#
# CHIEF_OFFICER:
# Own station.
#
# STATION_OFFICER:
# Own station.
#
# INVESTIGATOR:
# Not allowed.
# =========================================================

@router.get("/api/legal-sections/pending")
def get_all_pending_legal_sections(
    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user)
):

    reviewer_role = check_review_permission(current_user)

    pending_query = (
        db.query(FIRLegalSection, FIR)
        .join(
            FIR,
            FIR.id == FIRLegalSection.fir_id
        )
        .options(
            joinedload(FIRLegalSection.legal_provision)
        )
        .filter(
            FIRLegalSection.review_status == "PROPOSED"
        )
        .order_by(
            FIRLegalSection.created_at.desc(),
            FIRLegalSection.id.desc()
        )
    )

    # Non-admin reviewers can only see their own station.
    if reviewer_role in {
        "CHIEF_OFFICER",
        "STATION_OFFICER"
    }:

        if current_user.station_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is not assigned to a police station."
            )

        pending_query = pending_query.filter(
            FIR.station_id == current_user.station_id
        )

    pending_records = pending_query.all()

    items = []

    for link, fir in pending_records:

        item = link_dict(link)

        item["fir"] = {
            "id": int(fir.id),

            "fir_number": getattr(
                fir,
                "fir_number",
                None
            ),

            "title": getattr(
                fir,
                "title",
                None
            )
        }

        items.append(item)

    return {
        "total": len(items),
        "items": items
    }


# =========================================================
# 10. ADD LEGAL SECTION TO FIR
#
# ADMIN:
# ACCEPTED + is_applied = True
#
# CHIEF_OFFICER:
# PROPOSED + is_applied = False
#
# STATION_OFFICER:
# PROPOSED + is_applied = False
#
# INVESTIGATOR:
# PROPOSED + is_applied = False
# =========================================================

@router.post(
    "/api/firs/{fir_id}/legal-sections",
    status_code=status.HTTP_201_CREATED
)
def add_fir_legal_section(
    fir_id: int,

    payload: FIRLegalSectionCreate,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user)
):

    role = check_add_permission(current_user)

    # Verify role-based FIR access.
    get_accessible_fir(
        db,
        fir_id,
        current_user
    )

    today = date.today()

    # Verify provision is active and currently effective.
    provision = db.query(LegalProvision).filter(
        LegalProvision.id == payload.legal_provision_id,

        LegalProvision.is_active.is_(True),

        LegalProvision.effective_from <= today,

        or_(
            LegalProvision.effective_until.is_(None),
            LegalProvision.effective_until >= today
        )
    ).first()

    if provision is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active and currently applicable legal provision not found."
        )

    # Prevent duplicate linking.
    duplicate = db.query(FIRLegalSection).filter(
        FIRLegalSection.fir_id == fir_id,

        FIRLegalSection.legal_provision_id
        == payload.legal_provision_id
    ).first()

    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This legal section is already linked to the FIR."
        )

    # Admin additions are directly accepted.
    if role == "ADMIN":

        review_status = "ACCEPTED"

        is_applied = True

        reviewed_by = current_user.id

        reviewed_at = datetime.utcnow()

    # All other roles create proposals.
    else:

        review_status = "PROPOSED"

        is_applied = False

        reviewed_by = None

        reviewed_at = None

    row = FIRLegalSection(
        fir_id=fir_id,

        legal_provision_id=payload.legal_provision_id,

        suggestion_source="MANUAL",

        review_status=review_status,

        is_applied=is_applied,

        reviewed_by=reviewed_by,

        reviewed_at=reviewed_at,

        remarks=payload.remarks
    )

    try:

        db.add(row)

        db.commit()

        db.refresh(row)

        row = (
            db.query(FIRLegalSection)
            .options(
                joinedload(FIRLegalSection.legal_provision)
            )
            .filter(
                FIRLegalSection.id == row.id
            )
            .first()
        )

        return link_dict(row)

    except Exception:

        db.rollback()
        raise


# =========================================================
# 11. REVIEW LEGAL SECTION
#
# ADMIN:
# Can review all stations.
#
# CHIEF_OFFICER:
# Can review own station.
#
# STATION_OFFICER:
# Can review own station.
#
# INVESTIGATOR:
# Cannot review.
#
# ACCEPTED:
# is_applied = True
#
# REJECTED:
# is_applied = False
# =========================================================

@router.patch(
    "/api/firs/{fir_id}/legal-sections/{link_id}/review"
)
def review_fir_legal_section(
    fir_id: int,

    link_id: int,

    payload: FIRLegalSectionReview,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user)
):

    check_review_permission(current_user)

    # Verify FIR is within the reviewer's access scope.
    get_accessible_fir(
        db,
        fir_id,
        current_user
    )

    try:

        # Lock the proposal row while reviewing.
        row = (
            db.query(FIRLegalSection)
            .filter(
                FIRLegalSection.id == link_id,
                FIRLegalSection.fir_id == fir_id
            )
            .with_for_update()
            .first()
        )

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="FIR legal section not found."
            )

        current_status = str(
            getattr(
                row.review_status,
                "value",
                row.review_status
            )
        ).upper().strip()

        if current_status != "PROPOSED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This legal section has already been reviewed."
            )

        new_status = str(
            getattr(
                payload.review_status,
                "value",
                payload.review_status
            )
        ).upper().strip()

        if new_status not in {
            "ACCEPTED",
            "REJECTED"
        }:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Review status must be ACCEPTED or REJECTED."
            )

        row.review_status = new_status

        row.is_applied = (
            new_status == "ACCEPTED"
        )

        row.reviewed_by = current_user.id

        row.reviewed_at = datetime.utcnow()

        # Preserve original proposal remarks.
        # Store reviewer comments separately.
        row.review_remarks = payload.remarks

        db.commit()

        db.refresh(row)

        row = (
            db.query(FIRLegalSection)
            .options(
                joinedload(FIRLegalSection.legal_provision)
            )
            .filter(
                FIRLegalSection.id == row.id
            )
            .first()
        )

        return link_dict(row)

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
