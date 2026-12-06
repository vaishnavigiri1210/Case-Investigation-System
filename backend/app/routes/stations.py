from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.models.station import Station
from backend.app.models.user import User
from backend.app.models.fir import FIR
from backend.app.security.authentication import get_current_user
from backend.app.services.audit_service import create_audit_log


router = APIRouter(
    prefix="/api/stations",
    tags=["Station Management"],
)


# =========================================================
# ADMIN ACCESS
# =========================================================

def require_admin(current_user: User):
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Only ADMIN can manage police stations.",
        )


# =========================================================
# STATION RESPONSE
# =========================================================

def station_to_dict(station, officer_count=0, fir_count=0):
    return {
        "id": station.id,
        "station_code": station.station_code,
        "station_name": station.station_name,
        "district": station.district,
        "state": station.state,
        "address": station.address,
        "contact_number": station.contact_number,
        "email": station.email,
        "is_active": bool(station.is_active),
        "officer_count": officer_count,
        "fir_count": fir_count,
        "created_at": (
            station.created_at.isoformat()
            if station.created_at else None
        ),
        "updated_at": (
            station.updated_at.isoformat()
            if station.updated_at else None
        ),
    }


# =========================================================
# VALIDATION
# =========================================================

def validate_station_payload(data: dict, creating=False):
    required = [
        "station_code",
        "station_name",
        "district",
    ]

    for field in required:
        value = data.get(field)

        if creating and (
            value is None or not str(value).strip()
        ):
            raise HTTPException(
                status_code=422,
                detail=f"{field} is required.",
            )

        if value is not None and not str(value).strip():
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be empty.",
            )


# =========================================================
# STATION SUMMARY
# =========================================================

@router.get("/summary")
def station_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)

    total = db.query(Station).count()

    active = db.query(Station).filter(
        Station.is_active.is_(True)
    ).count()

    inactive = total - active

    total_officers = db.query(User).filter(
        User.station_id.isnot(None)
    ).count()

    total_firs = db.query(FIR).count()

    return {
        "total_stations": total,
        "active_stations": active,
        "inactive_stations": inactive,
        "assigned_officers": total_officers,
        "total_firs": total_firs,
    }


# =========================================================
# LIST STATIONS
# =========================================================

@router.get("")
def list_stations(
    search: str | None = Query(default=None, max_length=150),
    district: str | None = Query(default=None, max_length=100),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)

    query = db.query(Station)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Station.station_name.ilike(term))
            | (Station.station_code.ilike(term))
            | (Station.district.ilike(term))
        )

    if district:
        query = query.filter(
            Station.district.ilike(district.strip())
        )

    if active_only:
        query = query.filter(
            Station.is_active.is_(True)
        )

    stations = query.order_by(
        Station.station_name.asc()
    ).all()

    items = []

    for station in stations:
        officer_count = db.query(func.count(User.id)).filter(
            User.station_id == station.id
        ).scalar() or 0

        fir_count = db.query(func.count(FIR.id)).filter(
            FIR.station_id == station.id
        ).scalar() or 0

        items.append(
            station_to_dict(
                station,
                officer_count,
                fir_count,
            )
        )

    return {
        "total": len(items),
        "items": items,
    }


# =========================================================
# GET SINGLE STATION
# =========================================================

@router.get("/{station_id}")
def get_station(
    station_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)

    station = db.query(Station).filter(
        Station.id == station_id
    ).first()

    if station is None:
        raise HTTPException(
            status_code=404,
            detail="Police station not found.",
        )

    officer_count = db.query(func.count(User.id)).filter(
        User.station_id == station.id
    ).scalar() or 0

    fir_count = db.query(func.count(FIR.id)).filter(
        FIR.station_id == station.id
    ).scalar() or 0

    return station_to_dict(
        station,
        officer_count,
        fir_count,
    )


# =========================================================
# CREATE STATION
# =========================================================

@router.post("", status_code=201)
def create_station(
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    validate_station_payload(data, creating=True)

    station = Station(
        station_code=str(data["station_code"]).strip().upper(),
        station_name=str(data["station_name"]).strip(),
        district=str(data["district"]).strip(),
        state=str(data.get("state") or "Maharashtra").strip(),
        address=data.get("address"),
        contact_number=data.get("contact_number"),
        email=data.get("email"),
        is_active=True,
    )

    db.add(station)

    try:
        db.flush()

        create_audit_log(
            db=db,
            action="STATION_CREATED",
            user_id=current_user.id,
            entity_type="STATION",
            entity_id=station.id,
            description=(
                f"Police station {station.station_code} created."
            ),
            request=request,
        )

        db.commit()
        db.refresh(station)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Station code already exists. Use a unique code.",
        )

    return {
        "message": "Police station created successfully.",
        "station": station_to_dict(station),
    }


# =========================================================
# UPDATE STATION
# =========================================================

@router.put("/{station_id}")
def update_station(
    station_id: int,
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)

    station = db.query(Station).filter(
        Station.id == station_id
    ).first()

    if station is None:
        raise HTTPException(
            status_code=404,
            detail="Police station not found.",
        )

    allowed_fields = {
        "station_code",
        "station_name",
        "district",
        "state",
        "address",
        "contact_number",
        "email",
    }

    validate_station_payload(data)

    for field in allowed_fields:
        if field in data:
            value = data[field]

            if field in {
                "station_code",
                "station_name",
                "district",
                "state",
            }:
                value = str(value).strip()

            if field == "station_code":
                value = value.upper()

            setattr(station, field, value)

    try:
        create_audit_log(
            db=db,
            action="STATION_UPDATED",
            user_id=current_user.id,
            entity_type="STATION",
            entity_id=station.id,
            description=(
                f"Police station {station.station_code} details updated."
            ),
            request=request,
        )

        db.commit()
        db.refresh(station)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Station code already exists.",
        )

    return {
        "message": "Station details updated successfully.",
        "station": station_to_dict(station),
    }


# =========================================================
# ACTIVATE / DEACTIVATE STATION
# =========================================================

@router.patch("/{station_id}/status")
def update_station_status(
    station_id: int,
    data: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)

    if "is_active" not in data or not isinstance(
        data["is_active"], bool
    ):
        raise HTTPException(
            status_code=422,
            detail="is_active must be true or false.",
        )

    station = db.query(Station).filter(
        Station.id == station_id
    ).first()

    if station is None:
        raise HTTPException(
            status_code=404,
            detail="Police station not found.",
        )

    station.is_active = data["is_active"]

    create_audit_log(
        db=db,
        action="STATION_STATUS_UPDATED",
        user_id=current_user.id,
        entity_type="STATION",
        entity_id=station.id,
        description=(
            f"Police station {station.station_code} "
            f"{'activated' if station.is_active else 'deactivated'}."
        ),
        request=request,
    )

    db.commit()
    db.refresh(station)

    return {
        "message": (
            "Station activated successfully."
            if station.is_active
            else "Station deactivated successfully."
        ),
        "station": station_to_dict(station),
    }