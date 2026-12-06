
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.fir import FIR, Person, FIRPerson
from backend.app.models.user import User
from backend.app.schemas.fir import PersonCreate, FIRPersonCreate
from backend.app.security.authentication import get_current_user
from backend.app.schemas.fir import (
    PersonCreate,
    PersonUpdate,
    FIRPersonCreate
)

router = APIRouter(prefix="/api/persons", tags=["Persons"])


def check_fir_access(fir: FIR, current_user: User):
    """Allow admins all FIRs; other users only their station's FIRs."""
    if current_user.role != "ADMIN" and fir.station_id != current_user.station_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this FIR.",
        )


def person_to_dict(person: Person):
    return {
        "id": person.id,
        "full_name": person.full_name,
        "alias_name": person.alias_name,
        "age": person.age,
        "gender": person.gender,
        "contact_number": person.contact_number,
        "email": person.email,
        "address": person.address,
        "identification_reference": person.identification_reference,
        "description": person.description,
        "created_at": person.created_at,
        "updated_at": person.updated_at,
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_person(
    person_data: PersonCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a person record."""

    person = Person(**person_data.model_dump())

    db.add(person)
    db.commit()
    db.refresh(person)

    return {
        "message": "Person created successfully.",
        "person": person_to_dict(person),
    }


@router.get("/")
def list_persons(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List persons visible through FIRs accessible to the current user."""

    limit = min(max(limit, 1), 500)
    skip = max(skip, 0)

    query = db.query(Person).join(
        FIRPerson, FIRPerson.person_id == Person.id
    ).join(
        FIR, FIR.id == FIRPerson.fir_id
    )

    if current_user.role != "ADMIN":
        if current_user.station_id is None:
            return {"total": 0, "persons": []}

        query = query.filter(FIR.station_id == current_user.station_id)

    query = query.distinct()
    total = query.count()
    persons = query.order_by(Person.id.desc()).offset(skip).limit(limit).all()

    return {
        "total": total,
        "persons": [person_to_dict(person) for person in persons],
    }


@router.get("/{person_id}")
def get_person(
    person_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get person details and their linked FIRs."""

    person = db.query(Person).filter(Person.id == person_id).first()

    if person is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Person not found.",
        )

    links_query = db.query(FIRPerson).join(
        FIR, FIR.id == FIRPerson.fir_id
    ).filter(FIRPerson.person_id == person_id)

    if current_user.role != "ADMIN":
        if current_user.station_id is None:
            raise HTTPException(status_code=403, detail="Access denied.")

        links_query = links_query.filter(
            FIR.station_id == current_user.station_id
        )

    links = links_query.all()

    return {
        "person": person_to_dict(person),
        "linked_firs": [
            {
                "fir_id": link.fir.id,
                "fir_number": link.fir.fir_number,
                "title": link.fir.title,
                "station_id": link.fir.station_id,
                "person_role": link.person_role,
                "remarks": link.remarks,
            }
            for link in links
        ],
    }


@router.put("/{person_id}")
def update_person(
    person_id: int,
    payload: PersonUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Find person
    person = (
        db.query(Person)
        .filter(Person.id == person_id)
        .first()
    )

    if not person:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Person not found"
        )

    # Check access through an accessible FIR
    query = (
        db.query(FIRPerson)
        .join(FIR, FIRPerson.fir_id == FIR.id)
        .filter(FIRPerson.person_id == person_id)
    )

    user_role = getattr(
        current_user.role,
        "value",
        current_user.role
    )

    if user_role != "ADMIN":
        query = query.filter(
            FIR.station_id == current_user.station_id
        )

    if not query.first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Person not found or access denied"
        )

    # Update only fields supplied by the user
    update_data = payload.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update data provided"
        )

    for field, value in update_data.items():
        setattr(person, field, value)

    try:
        db.commit()
        db.refresh(person)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Person updated successfully",
        "person": person_to_dict(person)
    }

@router.post(
    "/firs/{fir_id}/associate",
    status_code=status.HTTP_201_CREATED,
)
def associate_person_with_fir(
    fir_id: int,
    association: FIRPersonCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Associate an existing person with an FIR."""

    fir = db.query(FIR).filter(FIR.id == fir_id).first()

    if fir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found.",
        )

    check_fir_access(fir, current_user)

    person = db.query(Person).filter(
        Person.id == association.person_id
    ).first()

    if person is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Person not found.",
        )

    existing_link = db.query(FIRPerson).filter(
        FIRPerson.fir_id == fir_id,
        FIRPerson.person_id == association.person_id,
        FIRPerson.person_role == association.person_role,
    ).first()

    if existing_link:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This person is already associated with this FIR using the same role.",
        )

    link = FIRPerson(
        fir_id=fir_id,
        person_id=association.person_id,
        person_role=association.person_role,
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
            detail="Person association already exists.",
        )

    return {
        "message": "Person successfully associated with FIR.",
        "association": {
            "id": link.id,
            "fir_id": link.fir_id,
            "person_id": link.person_id,
            "person_role": link.person_role,
            "remarks": link.remarks,
        },
    }
