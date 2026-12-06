from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
)
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.models.fir import FIR
from backend.app.security.authentication import get_current_user


router = APIRouter(
    prefix="/api/organization",
    tags=["Organization Directory"],
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
UPLOAD_DIR = (
    PROJECT_ROOT
    / "frontend"
    / "assets"
    / "uploads"
    / "officers"
)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

MAX_IMAGE_SIZE = 5 * 1024 * 1024


def require_directory_access(user: User):
    if user.role not in {"ADMIN", "STATION_OFFICER"}:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to view this directory.",
        )

    if user.role == "STATION_OFFICER" and not user.station_id:
        raise HTTPException(
            status_code=403,
            detail="Your account has no assigned police station.",
        )


def officer_report(db: Session, officer: User):
    base_query = db.query(FIR).filter(
        FIR.assigned_to == officer.id
    )

    total = base_query.count()

    solved = base_query.filter(
        FIR.status == "SOLVED"
    ).count()

    closed = base_query.filter(
        FIR.status == "CLOSED"
    ).count()

    pending = base_query.filter(
        FIR.status == "PENDING"
    ).count()

    under_investigation = base_query.filter(
        FIR.status == "UNDER_INVESTIGATION"
    ).count()

    registered = base_query.filter(
        FIR.status == "REGISTERED"
    ).count()

    return {
        "total_cases": total,
        "solved_cases": solved,
        "closed_cases": closed,
        "pending_cases": pending,
        "under_investigation_cases": under_investigation,
        "registered_cases": registered,
    }


def serialize_officer(db: Session, officer: User):
    station = officer.station

    return {
        "id": officer.id,
        "full_name": officer.full_name,
        "email": officer.email,
        "badge_number": officer.badge_number,
        "phone_number": officer.phone_number,
        "role": officer.role,
        "is_active": bool(officer.is_active),
        "station_id": officer.station_id,
        "station_name": (
            station.station_name if station else None
        ),
        "profile_image": (
            f"/assets/uploads/officers/{Path(officer.profile_image_path).name}"
            if officer.profile_image_path
            else None
        ),
        "report": officer_report(db, officer),
    }


@router.get("/directory")
def get_organization_directory(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_directory_access(current_user)

    station_query = db.query(Station)

    if current_user.role == "STATION_OFFICER":
        station_query = station_query.filter(
            Station.id == current_user.station_id
        )

    stations = station_query.order_by(
        Station.station_name.asc()
    ).all()

    result = []

    total_chief_officers = 0
    total_investigators = 0
    total_cases = 0
    total_solved_cases = 0

    for station in stations:

        chief_query = db.query(User).filter(
            User.station_id == station.id,
            User.role == "STATION_OFFICER",
        )

        if current_user.role == "STATION_OFFICER":
            chief_query = chief_query.filter(
                User.id == current_user.id
            )

        chief_officers = chief_query.order_by(
            User.full_name.asc()
        ).all()

        chief_data = []

        for chief in chief_officers:

            investigators = db.query(User).options(
                joinedload(User.station)
            ).filter(
                User.station_id == station.id,
                User.role == "INVESTIGATOR",
                User.created_by == chief.id,
            ).order_by(
                User.full_name.asc()
            ).all()

            # Include investigators assigned to this station
            # even if created_by was not recorded as this chief.
            if current_user.role == "STATION_OFFICER":
                investigator_query = db.query(User).options(
                    joinedload(User.station)
                ).filter(
                    User.station_id == station.id,
                    User.role == "INVESTIGATOR",
                )
                investigators = investigator_query.order_by(
                    User.full_name.asc()
                ).all()

            investigator_data = []

            for investigator in investigators:
                report = officer_report(db, investigator)

                investigator_data.append({
                    **serialize_officer(db, investigator),
                })

                total_investigators += 1
                total_cases += report["total_cases"]
                total_solved_cases += report["solved_cases"]

            chief_data.append({
                "id": chief.id,
                "full_name": chief.full_name,
                "email": chief.email,
                "badge_number": chief.badge_number,
                "phone_number": chief.phone_number,
                "is_active": bool(chief.is_active),
                "profile_image": (
                    f"/assets/uploads/officers/{Path(chief.profile_image_path).name}"
                    if chief.profile_image_path
                    else None
                ),
                "investigators": investigator_data,
                "investigator_count": len(investigator_data),
            })

            total_chief_officers += 1

        station_fir_query = db.query(FIR).filter(
            FIR.station_id == station.id
        )

        station_total_firs = station_fir_query.count()

        station_solved_firs = station_fir_query.filter(
            FIR.status == "SOLVED"
        ).count()

        result.append({
            "id": station.id,
            "station_code": station.station_code,
            "station_name": station.station_name,
            "district": station.district,
            "state": station.state,
            "address": station.address,
            "contact_number": station.contact_number,
            "is_active": bool(station.is_active),
            "chief_officers": chief_data,
            "chief_officer_count": len(chief_data),
            "total_firs": station_total_firs,
            "solved_firs": station_solved_firs,
        })

    return {
        "status": "success",
        "summary": {
            "total_stations": len(stations),
            "total_chief_officers": total_chief_officers,
            "total_investigators": total_investigators,
            "investigator_assigned_cases": total_cases,
            "investigator_solved_cases": total_solved_cases,
        },
        "stations": result,
    }


@router.post("/officers/{officer_id}/photo")
async def upload_officer_photo(
    officer_id: int,
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_directory_access(current_user)

    officer = db.query(User).filter(
        User.id == officer_id,
        User.role.in_(["STATION_OFFICER", "INVESTIGATOR"]),
    ).first()

    if officer is None:
        raise HTTPException(
            status_code=404,
            detail="Officer not found.",
        )

    if (
        current_user.role == "STATION_OFFICER"
        and officer.station_id != current_user.station_id
    ):
        raise HTTPException(
            status_code=403,
            detail="You can only upload photos for your own station.",
        )

    extension = ALLOWED_IMAGE_TYPES.get(photo.content_type)

    if not extension:
        raise HTTPException(
            status_code=415,
            detail="Only JPG, PNG and WEBP images are allowed.",
        )

    content = await photo.read(MAX_IMAGE_SIZE + 1)

    if not content or len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image must be smaller than 5 MB.",
        )

    # Verify actual file signature instead of trusting MIME type.
    valid_signature = (
        (extension == ".jpg" and content.startswith(b"\xff\xd8\xff"))
        or (
            extension == ".png"
            and content.startswith(b"\x89PNG\r\n\x1a\n")
        )
        or (
            extension == ".webp"
            and content.startswith(b"RIFF")
            and content[8:12] == b"WEBP"
        )
    )

    if not valid_signature:
        raise HTTPException(
            status_code=415,
            detail="The uploaded file is not a valid image.",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid4().hex}{extension}"
    destination = UPLOAD_DIR / filename

    try:
        destination.write_bytes(content)

        old_path = officer.profile_image_path

        officer.profile_image_path = filename

        db.commit()
        db.refresh(officer)

        if old_path:
            old_file = UPLOAD_DIR / Path(old_path).name

            if old_file.is_file() and old_file != destination:
                old_file.unlink(missing_ok=True)

    except Exception:
        db.rollback()

        if destination.exists():
            destination.unlink(missing_ok=True)

        raise

    return {
        "message": "Officer photo uploaded successfully.",
        "profile_image": f"/assets/uploads/officers/{filename}",
    }