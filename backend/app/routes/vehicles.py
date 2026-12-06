
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.fir import FIR, Vehicle, FIRVehicle
from backend.app.models.user import User
from backend.app.schemas.fir import VehicleCreate, FIRVehicleCreate
from backend.app.security.authentication import get_current_user


router = APIRouter(prefix="/api/vehicles", tags=["Vehicles"])


def check_fir_access(fir: FIR, current_user: User):
    if current_user.role != "ADMIN" and fir.station_id != current_user.station_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this FIR.",
        )


def vehicle_to_dict(vehicle: Vehicle):
    return {
        "id": vehicle.id,
        "registration_number": vehicle.registration_number,
        "vehicle_type": vehicle.vehicle_type,
        "brand": vehicle.brand,
        "model": vehicle.model,
        "color": vehicle.color,
        "description": vehicle.description,
        "created_at": vehicle.created_at,
        "updated_at": vehicle.updated_at,
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_vehicle(
    vehicle_data: VehicleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    vehicle = Vehicle(**vehicle_data.model_dump())

    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)

    return {
        "message": "Vehicle created successfully.",
        "vehicle": vehicle_to_dict(vehicle),
    }


@router.get("/")
def list_vehicles(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    limit = min(max(limit, 1), 500)
    skip = max(skip, 0)

    query = (
        db.query(Vehicle)
        .join(FIRVehicle, FIRVehicle.vehicle_id == Vehicle.id)
        .join(FIR, FIR.id == FIRVehicle.fir_id)
    )

    if current_user.role != "ADMIN":
        if current_user.station_id is None:
            return {"total": 0, "vehicles": []}

        query = query.filter(FIR.station_id == current_user.station_id)

    query = query.distinct()
    total = query.count()

    vehicles = (
        query.order_by(Vehicle.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "vehicles": [vehicle_to_dict(vehicle) for vehicle in vehicles],
    }


@router.get("/{vehicle_id}")
def get_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()

    if vehicle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found.",
        )

    links_query = (
        db.query(FIRVehicle)
        .join(FIR, FIR.id == FIRVehicle.fir_id)
        .filter(FIRVehicle.vehicle_id == vehicle_id)
    )

    if current_user.role != "ADMIN":
        if current_user.station_id is None:
            raise HTTPException(status_code=403, detail="Access denied.")

        links_query = links_query.filter(
            FIR.station_id == current_user.station_id
        )

    links = links_query.all()

    return {
        "vehicle": vehicle_to_dict(vehicle),
        "linked_firs": [
            {
                "fir_id": link.fir.id,
                "fir_number": link.fir.fir_number,
                "title": link.fir.title,
                "station_id": link.fir.station_id,
                "remarks": link.remarks,
            }
            for link in links
        ],
    }


@router.post(
    "/firs/{fir_id}/associate",
    status_code=status.HTTP_201_CREATED,
)
def associate_vehicle_with_fir(
    fir_id: int,
    association: FIRVehicleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fir = db.query(FIR).filter(FIR.id == fir_id).first()

    if fir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found.",
        )

    check_fir_access(fir, current_user)

    vehicle = db.query(Vehicle).filter(
        Vehicle.id == association.vehicle_id
    ).first()

    if vehicle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found.",
        )

    existing_link = db.query(FIRVehicle).filter(
        FIRVehicle.fir_id == fir_id,
        FIRVehicle.vehicle_id == association.vehicle_id,
    ).first()

    if existing_link:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This vehicle is already associated with this FIR.",
        )

    link = FIRVehicle(
        fir_id=fir_id,
        vehicle_id=association.vehicle_id,
        remarks=association.remarks,
    )

    db.add(link)

    try:
        db.commit()
        db.refresh(link)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vehicle association already exists.",
        )

    return {
        "message": "Vehicle successfully associated with FIR.",
        "association": {
            "id": link.id,
            "fir_id": link.fir_id,
            "vehicle_id": link.vehicle_id,
            "remarks": link.remarks,
        },
    }
