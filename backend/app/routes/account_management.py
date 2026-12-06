
from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException,
    Request, UploadFile, status
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.station import Station
from backend.app.models.user import User
from backend.app.security.authentication import (
    get_current_user,
    get_password_hash,
)
from backend.app.services.audit_service import create_audit_log


router = APIRouter(
    prefix="/api/accounts",
    tags=["Account Registration"],
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

UPLOAD_DIR = (
    PROJECT_ROOT
    / "frontend"
    / "assets"
    / "uploads"
    / "officers"
)

MAX_IMAGE_SIZE = 5 * 1024 * 1024

IMAGE_SIGNATURES = {
    "image/jpeg": (
        ".jpg",
        lambda b: b.startswith(b"\xff\xd8\xff"),
    ),
    "image/png": (
        ".png",
        lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    ),
    "image/webp": (
        ".webp",
        lambda b: (
            len(b) >= 12
            and b[:4] == b"RIFF"
            and b[8:12] == b"WEBP"
        ),
    ),
}


def validate_image(upload: UploadFile, content: bytes) -> str:

    if not content:
        raise HTTPException(
            status_code=422,
            detail="Profile photo is required.",
        )

    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Profile photo must be 5 MB or smaller.",
        )

    signature = IMAGE_SIGNATURES.get(
        upload.content_type or ""
    )

    if signature is None or not signature[1](content):
        raise HTTPException(
            status_code=415,
            detail="Only valid JPG, PNG or WEBP images are allowed.",
        )

    return signature[0]


def validate_person(
    full_name: str,
    email: str,
    password: str,
    phone_number: str | None,
):

    if len(full_name.strip()) < 2:
        raise HTTPException(
            status_code=422,
            detail="Full name must contain at least 2 characters.",
        )

    normalized_email = email.strip().lower()

    if (
        "@" not in normalized_email
        or "." not in normalized_email.split("@")[-1]
    ):
        raise HTTPException(
            status_code=422,
            detail="Enter a valid email address.",
        )

    if len(password) < 8:
        raise HTTPException(
            status_code=422,
            detail="Password must contain at least 8 characters.",
        )

    if phone_number and len(phone_number.strip()) > 20:
        raise HTTPException(
            status_code=422,
            detail="Phone number is too long.",
        )

    return normalized_email


def check_unique_user(
    db: Session,
    email: str,
    badge_number: str | None,
):

    if db.query(User).filter(
        User.email == email
    ).first():
        raise HTTPException(
            status_code=409,
            detail="This email is already registered.",
        )

    if badge_number and db.query(User).filter(
        User.badge_number == badge_number
    ).first():
        raise HTTPException(
            status_code=409,
            detail="This badge number is already registered.",
        )


def save_photo(content: bytes, extension: str) -> str:

    UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    filename = f"{uuid4().hex}{extension}"

    target = UPLOAD_DIR / filename

    target.write_bytes(content)

    return filename


def cleanup_photo(filename: str | None):

    if not filename:
        return

    try:
        (
            UPLOAD_DIR / Path(filename).name
        ).unlink(missing_ok=True)

    except OSError:
        pass


def user_response(user: User):

    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "badge_number": user.badge_number,
        "phone_number": user.phone_number,
        "role": user.role,
        "station_id": user.station_id,
        "profile_image": (
            f"/assets/uploads/officers/"
            f"{Path(user.profile_image_path).name}"
            if user.profile_image_path
            else None
        ),
        "is_active": bool(user.is_active),
        "created_at": (
            user.created_at.isoformat()
            if user.created_at
            else None
        ),
    }


# =========================================================
# ADMIN: CREATE POLICE STATION + CHIEF OFFICER
# =========================================================

@router.post(
    "/stations-with-chief",
    status_code=status.HTTP_201_CREATED,
)
async def create_station_with_chief(

    request: Request,

    station_code: str = Form(..., min_length=2, max_length=30),
    station_name: str = Form(..., min_length=2, max_length=150),
    district: str = Form(..., min_length=2, max_length=100),

    state: str = Form("Maharashtra", max_length=100),
    address: str | None = Form(None),
    station_contact_number: str | None = Form(None, max_length=20),
    station_email: str | None = Form(None, max_length=150),

    chief_full_name: str = Form(..., min_length=2, max_length=150),
    chief_email: str = Form(..., min_length=5, max_length=150),
    chief_password: str = Form(..., min_length=8, max_length=128),
    chief_badge_number: str | None = Form(None, max_length=50),
    chief_phone_number: str | None = Form(None, max_length=20),

    chief_photo: UploadFile = File(...),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Only ADMIN can create police stations and Chief Officer accounts.",
        )

    normalized_email = validate_person(
        chief_full_name,
        chief_email,
        chief_password,
        chief_phone_number,
    )

    badge = (
        chief_badge_number.strip()
        if chief_badge_number and chief_badge_number.strip()
        else None
    )

    check_unique_user(
        db,
        normalized_email,
        badge,
    )

    code = station_code.strip().upper()

    if db.query(Station).filter(
        Station.station_code == code
    ).first():

        raise HTTPException(
            status_code=409,
            detail="This station code already exists.",
        )

    photo_bytes = await chief_photo.read(
        MAX_IMAGE_SIZE + 1
    )

    extension = validate_image(
        chief_photo,
        photo_bytes,
    )

    photo_filename = save_photo(
        photo_bytes,
        extension,
    )

    try:

        station = Station(
            station_code=code,
            station_name=station_name.strip(),
            district=district.strip(),
            state=(state or "Maharashtra").strip(),
            address=(
                address.strip()
                if address and address.strip()
                else None
            ),
            contact_number=(
                station_contact_number.strip()
                if station_contact_number
                else None
            ),
            email=(
                station_email.strip().lower()
                if station_email
                else None
            ),
            is_active=True,
        )

        db.add(station)
        db.flush()

        chief = User(
            station_id=station.id,
            full_name=chief_full_name.strip(),
            email=normalized_email,
            password_hash=get_password_hash(
                chief_password
            ),
            badge_number=badge,
            role="STATION_OFFICER",
            phone_number=(
                chief_phone_number.strip()
                if chief_phone_number
                else None
            ),
            profile_image_path=photo_filename,
            is_active=True,
            failed_login_attempts=0,
            created_by=current_user.id,
        )

        db.add(chief)
        db.flush()

        create_audit_log(
            db=db,
            action="STATION_CREATED",
            user_id=current_user.id,
            entity_type="STATION",
            entity_id=station.id,
            description=(
                f"Station {station.station_code} "
                "created with its Chief Officer."
            ),
            request=request,
        )

        create_audit_log(
            db=db,
            action="CHIEF_OFFICER_CREATED",
            user_id=current_user.id,
            entity_type="USER",
            entity_id=chief.id,
            description=(
                f"Chief Officer account created for "
                f"station {station.station_code}."
            ),
            request=request,
        )

        db.commit()

        db.refresh(station)
        db.refresh(chief)

        return {
            "message": (
                "Police station and Chief Officer account "
                "created successfully."
            ),
            "station": {
                "id": station.id,
                "station_code": station.station_code,
                "station_name": station.station_name,
                "district": station.district,
            },
            "chief_officer": user_response(chief),
        }

    except IntegrityError:

        db.rollback()
        cleanup_photo(photo_filename)

        raise HTTPException(
            status_code=409,
            detail=(
                "Station code, email or badge number "
                "already exists."
            ),
        )

    except Exception:

        db.rollback()
        cleanup_photo(photo_filename)
        raise


# =========================================================
# CHIEF OFFICER: REGISTER INVESTIGATOR
# =========================================================

@router.post(
    "/investigators",
    status_code=status.HTTP_201_CREATED,
)
async def create_investigator(

    request: Request,

    full_name: str = Form(..., min_length=2, max_length=150),
    email: str = Form(..., min_length=5, max_length=150),
    password: str = Form(..., min_length=8, max_length=128),

    badge_number: str | None = Form(None, max_length=50),
    phone_number: str | None = Form(None, max_length=20),

    profile_photo: UploadFile = File(...),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    if current_user.role != "STATION_OFFICER":
        raise HTTPException(
            status_code=403,
            detail="Only a Chief Officer can register investigators.",
        )

    if not current_user.station_id:
        raise HTTPException(
            status_code=403,
            detail="Your account is not linked to a police station.",
        )

    normalized_email = validate_person(
        full_name,
        email,
        password,
        phone_number,
    )

    badge = (
        badge_number.strip()
        if badge_number and badge_number.strip()
        else None
    )

    check_unique_user(
        db,
        normalized_email,
        badge,
    )

    station = db.query(Station).filter(
        Station.id == current_user.station_id,
        Station.is_active.is_(True),
    ).first()

    if station is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "Your assigned police station is inactive "
                "or unavailable."
            ),
        )

    photo_bytes = await profile_photo.read(
        MAX_IMAGE_SIZE + 1
    )

    extension = validate_image(
        profile_photo,
        photo_bytes,
    )

    photo_filename = save_photo(
        photo_bytes,
        extension,
    )

    try:

        investigator = User(
            station_id=current_user.station_id,
            full_name=full_name.strip(),
            email=normalized_email,
            password_hash=get_password_hash(password),
            badge_number=badge,
            role="INVESTIGATOR",
            phone_number=(
                phone_number.strip()
                if phone_number
                else None
            ),
            profile_image_path=photo_filename,
            is_active=True,
            failed_login_attempts=0,
            created_by=current_user.id,
        )

        db.add(investigator)
        db.flush()

        create_audit_log(
            db=db,
            action="INVESTIGATOR_CREATED",
            user_id=current_user.id,
            entity_type="USER",
            entity_id=investigator.id,
            description=(
                "Investigator account created for station "
                f"{station.station_code}."
            ),
            request=request,
        )

        db.commit()
        db.refresh(investigator)

        return {
            "message": (
                "Investigator account created successfully "
                "and linked to your police station."
            ),
            "officer": user_response(investigator),
        }

    except IntegrityError:

        db.rollback()
        cleanup_photo(photo_filename)

        raise HTTPException(
            status_code=409,
            detail="Email or badge number already exists.",
        )

    except Exception:

        db.rollback()
        cleanup_photo(photo_filename)
        raise
