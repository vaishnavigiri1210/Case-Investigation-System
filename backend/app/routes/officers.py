
from pathlib import Path
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.security.authentication import (
    get_current_user,
    get_password_hash,
)
from backend.app.services.audit_service import create_audit_log


router = APIRouter(
    prefix="/api/officers",
    tags=["Officer Management"],
)


# =========================================================
# REQUEST SCHEMAS
# =========================================================

class OfficerCreate(BaseModel):
    """
    Retained for backward compatibility with existing clients.

    Account creation is handled by account_management.py
    because profile photo is mandatory.
    """

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    email: EmailStr

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    badge_number: Optional[str] = Field(
        default=None,
        max_length=50,
    )

    phone_number: Optional[str] = Field(
        default=None,
        max_length=20,
    )

    role: str = "INVESTIGATOR"

    station_id: Optional[int] = None


class OfficerUpdate(BaseModel):

    full_name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    email: Optional[EmailStr] = None

    password: Optional[str] = Field(
        default=None,
        min_length=8,
        max_length=128,
    )

    badge_number: Optional[str] = Field(
        default=None,
        max_length=50,
    )

    phone_number: Optional[str] = Field(
        default=None,
        max_length=20,
    )

    role: Optional[str] = None

    station_id: Optional[int] = None


class OfficerStatusUpdate(BaseModel):
    is_active: bool


# =========================================================
# ROLE HELPERS
# =========================================================

def normalize_role(role) -> str:
    """
    Supports both normal string roles and Enum roles.
    """

    return str(
        getattr(role, "value", role)
    ).upper().strip()


def require_management_role(user: User):
    """
    Only Admin and Chief Officer can access
    Officer Management.
    """

    user_role = normalize_role(user.role)

    if user_role not in {
        "ADMIN",
        "STATION_OFFICER",
    }:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to manage officers.",
        )

    if (
        user_role == "STATION_OFFICER"
        and not user.station_id
    ):

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a police station.",
        )


def get_manageable_roles(user: User):
    """
    ADMIN:
        Can manage ONLY Chief Officers.

    STATION_OFFICER:
        Can manage ONLY Investigators.
    """

    user_role = normalize_role(user.role)

    if user_role == "ADMIN":

        return {
            "STATION_OFFICER",
        }

    if user_role == "STATION_OFFICER":

        return {
            "INVESTIGATOR",
        }

    return set()


# =========================================================
# VALIDATE POLICE STATION
# =========================================================

def validate_station(
    db: Session,
    station_id: int,
    current_user: User,
):

    current_role = normalize_role(
        current_user.role
    )

    station = (
        db.query(Station)
        .filter(
            Station.id == station_id,
            Station.is_active.is_(True),
        )
        .first()
    )

    if station is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Police station not found or inactive.",
        )

    # Chief Officer can manage only own station.
    if (
        current_role == "STATION_OFFICER"
        and station.id != current_user.station_id
    ):

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You can only manage officers "
                "in your own police station."
            ),
        )

    return station


# =========================================================
# GET MANAGEABLE OFFICER
# =========================================================

def get_manageable_officer(
    db: Session,
    officer_id: int,
    current_user: User,
):
    """
    Fetches an officer only if the current user
    is authorized to manage that officer.

    Admin:
        STATION_OFFICER only.

    Chief Officer:
        INVESTIGATOR from own station only.
    """

    current_role = normalize_role(
        current_user.role
    )

    manageable_roles = get_manageable_roles(
        current_user
    )

    officer = (
        db.query(User)
        .options(
            joinedload(User.station)
        )
        .filter(
            User.id == officer_id
        )
        .first()
    )

    if officer is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Officer not found.",
        )

    officer_role = normalize_role(
        officer.role
    )

    if officer_role == "ADMIN":

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Administrator accounts cannot "
                "be managed through this module."
            ),
        )

    if officer_role not in manageable_roles:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot manage this officer's role.",
        )

    # Chief Officer can manage only own-station investigators.
    if (
        current_role == "STATION_OFFICER"
        and officer.station_id != current_user.station_id
    ):

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You can only manage officers "
                "in your own police station."
            ),
        )

    return officer


# =========================================================
# PROFILE PHOTO URL
# =========================================================

def get_profile_image_url(officer: User):

    filename = officer.profile_image_path

    if not filename:
        return None

    # Prevent directory traversal in the URL.
    safe_filename = Path(filename).name

    if not safe_filename:
        return None

    return (
        "/assets/uploads/officers/"
        f"{safe_filename}"
    )


# =========================================================
# OFFICER RESPONSE SERIALIZER
# =========================================================

def officer_to_dict(officer: User):

    return {

        "id": officer.id,

        "full_name": officer.full_name,

        "email": officer.email,

        "badge_number": officer.badge_number,

        "phone_number": officer.phone_number,

        "role": normalize_role(officer.role),

        "station_id": officer.station_id,

        "station_name": (
            officer.station.station_name
            if officer.station
            else None
        ),

        "profile_image": get_profile_image_url(
            officer
        ),

        "is_active": bool(officer.is_active),

        "last_login": (
            officer.last_login.isoformat()
            if officer.last_login
            else None
        ),

        "created_at": (
            officer.created_at.isoformat()
            if officer.created_at
            else None
        ),

    }


# =========================================================
# LIST OFFICERS
# GET /api/officers
# =========================================================

@router.get("")
def list_officers(

    search: Optional[str] = Query(
        default=None,
        max_length=150,
    ),

    role: Optional[str] = Query(
        default=None,
    ),

    active: Optional[bool] = Query(
        default=None,
    ),

    station_id: Optional[int] = Query(
        default=None,
    ),

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    ),

):

    require_management_role(current_user)

    current_role = normalize_role(
        current_user.role
    )

    manageable_roles = get_manageable_roles(
        current_user
    )

    # Base query: only manageable roles.
    query = (
        db.query(User)
        .options(
            joinedload(User.station)
        )
        .filter(
            User.role.in_(manageable_roles)
        )
    )

    # -----------------------------------------------------
    # CHIEF OFFICER: OWN STATION ONLY
    # -----------------------------------------------------

    if current_role == "STATION_OFFICER":

        query = query.filter(
            User.station_id == current_user.station_id
        )

    # -----------------------------------------------------
    # ADMIN: OPTIONAL STATION FILTER
    # -----------------------------------------------------

    elif (
        current_role == "ADMIN"
        and station_id is not None
    ):

        query = query.filter(
            User.station_id == station_id
        )

    # -----------------------------------------------------
    # ROLE FILTER
    # -----------------------------------------------------

    if role:

        normalized_role = normalize_role(role)

        if normalized_role not in manageable_roles:

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot view officers with this role.",
            )

        query = query.filter(
            User.role == normalized_role
        )

    # -----------------------------------------------------
    # ACTIVE / INACTIVE FILTER
    # -----------------------------------------------------

    if active is not None:

        query = query.filter(
            User.is_active.is_(active)
        )

    # -----------------------------------------------------
    # SEARCH
    # -----------------------------------------------------

    if search:

        term = f"%{search.strip()}%"

        query = query.filter(
            or_(
                User.full_name.ilike(term),
                User.email.ilike(term),
                User.badge_number.ilike(term),
            )
        )

    # -----------------------------------------------------
    # FETCH OFFICERS
    # -----------------------------------------------------

    officers = (
        query
        .order_by(
            User.created_at.desc()
        )
        .limit(500)
        .all()
    )

    return {

        "total": len(officers),

        "items": [
            officer_to_dict(officer)
            for officer in officers
        ],

    }


# =========================================================
# GET SINGLE OFFICER
# GET /api/officers/{officer_id}
# =========================================================

@router.get("/{officer_id}")
def get_officer(

    officer_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    ),

):

    require_management_role(current_user)

    officer = get_manageable_officer(
        db,
        officer_id,
        current_user,
    )

    return officer_to_dict(officer)


# =========================================================
# CREATE OFFICER
# POST /api/officers
#
# DISABLED:
# New registrations must include mandatory profile photo.
# Use account_management.py registration APIs.
# =========================================================

@router.post(
    "",
    status_code=status.HTTP_410_GONE,
)
def create_officer(

    payload: OfficerCreate,

    current_user: User = Depends(
        get_current_user
    ),

):

    require_management_role(current_user)

    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail=(
            "Officer registration has moved to "
            "/pages/account_management.html. "
            "Profile photo is mandatory for new accounts. "
            "Use POST /api/accounts/investigators "
            "or the Admin station registration API."
        ),
    )


# =========================================================
# UPDATE OFFICER
# PUT /api/officers/{officer_id}
# =========================================================

@router.put("/{officer_id}")
def update_officer(

    officer_id: int,

    payload: OfficerUpdate,

    request: Request,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    ),

):

    require_management_role(current_user)

    officer = get_manageable_officer(
        db,
        officer_id,
        current_user,
    )

    data = payload.model_dump(
        exclude_unset=True
    )

    if not data:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update fields were provided.",
        )

    # -----------------------------------------------------
    # ROLE UPDATE
    # -----------------------------------------------------

    if (
        "role" in data
        and data["role"] is not None
    ):

        new_role = normalize_role(
            data["role"]
        )

        if new_role not in get_manageable_roles(
            current_user
        ):

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot assign this role.",
            )

        officer.role = new_role

    # -----------------------------------------------------
    # STATION UPDATE
    # -----------------------------------------------------

    if "station_id" in data:

        if data["station_id"] is None:

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Station assignment cannot be empty.",
            )

        validate_station(
            db,
            data["station_id"],
            current_user,
        )

        officer.station_id = data["station_id"]

    # -----------------------------------------------------
    # NAME UPDATE
    # -----------------------------------------------------

    if (
        "full_name" in data
        and data["full_name"] is not None
    ):

        officer.full_name = data[
            "full_name"
        ].strip()

    # -----------------------------------------------------
    # EMAIL UPDATE
    # -----------------------------------------------------

    if (
        "email" in data
        and data["email"] is not None
    ):

        email = str(
            data["email"]
        ).strip().lower()

        duplicate = (
            db.query(User)
            .filter(
                User.email == email,
                User.id != officer.id,
            )
            .first()
        )

        if duplicate:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Email already belongs "
                    "to another account."
                ),
            )

        officer.email = email

    # -----------------------------------------------------
    # BADGE NUMBER UPDATE
    # -----------------------------------------------------

    if "badge_number" in data:

        badge = (
            data["badge_number"].strip()
            if data["badge_number"]
            else None
        )

        if badge:

            duplicate = (
                db.query(User)
                .filter(
                    User.badge_number == badge,
                    User.id != officer.id,
                )
                .first()
            )

            if duplicate:

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Badge number already belongs "
                        "to another account."
                    ),
                )

        officer.badge_number = badge

    # -----------------------------------------------------
    # PHONE NUMBER UPDATE
    # -----------------------------------------------------

    if "phone_number" in data:

        officer.phone_number = (
            data["phone_number"].strip()
            if data["phone_number"]
            else None
        )

    # -----------------------------------------------------
    # PASSWORD UPDATE
    # -----------------------------------------------------

    if data.get("password"):

        officer.password_hash = get_password_hash(
            data["password"]
        )

        officer.failed_login_attempts = 0

        officer.locked_until = None

    # -----------------------------------------------------
    # AUDIT + COMMIT
    # -----------------------------------------------------

    try:

        create_audit_log(
            db=db,
            action="OFFICER_UPDATED",
            user_id=current_user.id,
            entity_type="USER",
            entity_id=officer.id,
            description=(
                "Officer account details updated."
            ),
            request=request,
        )

        db.commit()

        db.refresh(officer)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or badge number already exists.",
        )

    except Exception:

        db.rollback()
        raise

    return {

        "message": "Officer details updated successfully.",

        "officer": officer_to_dict(officer),

    }


# =========================================================
# ACTIVATE / DEACTIVATE OFFICER
# PATCH /api/officers/{officer_id}/status
# =========================================================

@router.patch("/{officer_id}/status")
def update_officer_status(

    officer_id: int,

    payload: OfficerStatusUpdate,

    request: Request,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    ),

):

    require_management_role(current_user)

    officer = get_manageable_officer(
        db,
        officer_id,
        current_user,
    )

    # Do not allow self-deactivation.
    if officer.id == current_user.id:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account.",
        )

    officer.is_active = payload.is_active

    if not payload.is_active:

        officer.locked_until = None

        officer.failed_login_attempts = 0

    try:

        create_audit_log(
            db=db,
            action=(
                "OFFICER_ACTIVATED"
                if payload.is_active
                else "OFFICER_DEACTIVATED"
            ),
            user_id=current_user.id,
            entity_type="USER",
            entity_id=officer.id,
            description=(
                "Officer account activated."
                if payload.is_active
                else "Officer account deactivated."
            ),
            request=request,
        )

        db.commit()

        db.refresh(officer)

    except Exception:

        db.rollback()
        raise

    return {

        "message": (
            "Officer activated successfully."
            if officer.is_active
            else "Officer deactivated successfully."
        ),

        "officer": officer_to_dict(officer),

    }
