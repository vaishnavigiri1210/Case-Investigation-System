
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.models.fir import FIR
from backend.app.models.user import User
from backend.app.schemas.fir import FIRCreate, FIRUpdate


def create_fir(
    db: Session,
    fir_data: FIRCreate,
    current_user: User,
) -> FIR:
    """
    Register a new FIR under the authenticated user's station.
    Station ID and registered_by are taken from the logged-in user.
    """

    if not current_user.station_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to any police station.",
        )

    existing_fir = (
        db.query(FIR)
        .filter(
            FIR.station_id == current_user.station_id,
            FIR.fir_number == fir_data.fir_number,
        )
        .first()
    )

    if existing_fir:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This FIR number already exists in your police station.",
        )

    fir_values = fir_data.model_dump(exclude_unset=True)

    new_fir = FIR(
        **fir_values,
        station_id=current_user.station_id,
        registered_by=current_user.id,
    )

    try:
        db.add(new_fir)
        db.commit()
        db.refresh(new_fir)
        return new_fir

    except Exception:
        db.rollback()
        raise


def get_fir_by_id(
    db: Session,
    fir_id: int,
) -> FIR:
    """Retrieve a FIR using its database ID."""

    fir = (
        db.query(FIR)
        .filter(FIR.id == fir_id)
        .first()
    )

    if not fir:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found.",
        )

    return fir


def get_firs(
    db: Session,
    current_user: User,
    skip: int = 0,
    limit: int = 100,
) -> list:
    """
    Retrieve FIRs belonging to the authenticated user's station.
    Cross-station access will be handled through authorized routes.
    """

    if not current_user.station_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to any police station.",
        )

    if skip < 0 or limit < 1 or limit > 500:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid pagination values.",
        )

    return (
        db.query(FIR)
        .filter(FIR.station_id == current_user.station_id)
        .order_by(FIR.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def update_fir(
    db: Session,
    fir_id: int,
    fir_data: FIRUpdate,
    current_user: User,
) -> FIR:
    """Update a FIR belonging to the user's own station."""

    fir = get_fir_by_id(db, fir_id)

    if fir.station_id != current_user.station_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot update FIRs from another police station.",
        )

    update_data = fir_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(fir, field, value)

    try:
        db.commit()
        db.refresh(fir)
        return fir

    except Exception:
        db.rollback()
        raise
