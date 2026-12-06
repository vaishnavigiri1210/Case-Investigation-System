
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import date

from backend.app.models.legal_provision import (
    LegalProvision,
    FIRLegalSection
)
from backend.app.database import get_db, engine
from backend.app.models.fir import FIR, Person, FIRPerson
from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.schemas.fir import (
    FIRCreate,
    FIRUpdate,
    FIRResponse,
    PersonInFIR,
)
from backend.app.security.authentication import get_current_user
from backend.app.services.audit_service import create_audit_log


router = APIRouter(
    prefix="/api/firs",
    tags=["FIR Management"]
)


# =========================================================
# ROLE HELPERS
# =========================================================

def get_user_role(current_user: User) -> str:

    role = getattr(current_user, "role", None)

    if isinstance(role, dict):
        role = (
            role.get("value")
            or role.get("name")
            or role.get("role")
        )

    role = getattr(role, "value", role)

    role = str(role or "").strip().upper()
    role = role.replace("-", "_").replace(" ", "_")

    # Support both names used for the Chief Officer role.
    if role in ("STATION_OFFICER", "CHIEF_OFFICER"):
        return "CHIEF_OFFICER"

    return role


def require_investigator(current_user: User):

    if get_user_role(current_user) != "INVESTIGATOR":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Investigators are authorized to register or update FIR records."
        )


# =========================================================
# SAVE INVESTIGATOR-SELECTED LEGAL PROVISIONS
# =========================================================

def attach_selected_legal_provisions(
    db: Session,
    fir_id: int,
    crime_type_id: int | None,
    legal_provision_ids: list[int]
):

    if not legal_provision_ids:
        return

    if not crime_type_id:
        raise HTTPException(
            status_code=400,
            detail="Select a valid crime type before adding legal sections."
        )

    crime_type_exists = db.execute(
        text("""
            SELECT id
            FROM crime_types
            WHERE id = :crime_type_id
              AND is_active = 1
        """),
        {"crime_type_id": crime_type_id}
    ).scalar()

    if not crime_type_exists:
        raise HTTPException(
            status_code=400,
            detail="Selected crime type is invalid or inactive."
        )

    effective_date = db.execute(
        text("SELECT CURRENT_DATE()")
    ).scalar_one()

    unique_ids = list({
        int(value) for value in legal_provision_ids
    })

    for provision_id in unique_ids:

        mapping_exists = db.execute(
            text("""
                SELECT id
                FROM crime_type_legal_provisions
                WHERE crime_type_id = :crime_type_id
                  AND legal_provision_id = :provision_id
                  AND is_active = 1
                LIMIT 1
            """),
            {
                "crime_type_id": crime_type_id,
                "provision_id": provision_id
            }
        ).scalar()

        if not mapping_exists:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Legal provision ID {provision_id} "
                    "is not mapped to the selected crime type."
                )
            )

        provision = db.query(
            LegalProvision
        ).filter(
            LegalProvision.id == provision_id,
            LegalProvision.is_active.is_(True)
        ).first()

        if provision is None:
            raise HTTPException(
                status_code=400,
                detail=f"Legal provision ID {provision_id} is inactive or unavailable."
            )

        if (
            provision.effective_from > effective_date
            or (
                provision.effective_until is not None
                and provision.effective_until < effective_date
            )
        ):
            raise HTTPException(
                status_code=400,
                detail=f"Legal provision ID {provision_id} is not currently effective."
            )

        existing = db.query(
            FIRLegalSection
        ).filter(
            FIRLegalSection.fir_id == fir_id,
            FIRLegalSection.legal_provision_id == provision_id
        ).first()

        if existing:
            continue

        db.add(
            FIRLegalSection(
                fir_id=fir_id,
                legal_provision_id=provision_id,
                suggestion_source="MANUAL",
                review_status="PROPOSED",
                is_applied=False,
                reviewed_by=None,
                reviewed_at=None,
                remarks="Selected by investigator during FIR registration."
            )
        )

    db.flush()


# =========================================================
# ACCESS CONTROL
# =========================================================

def get_accessible_fir(
    db: Session,
    fir_id: int,
    current_user: User
) -> FIR:

    user_role = get_user_role(current_user)

    query = db.query(FIR).filter(
        FIR.id == fir_id
    )

    if user_role == "ADMIN":
        pass

    elif user_role == "CHIEF_OFFICER":

        if current_user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station."
            )

        query = query.filter(
            FIR.station_id == current_user.station_id
        )

    elif user_role == "INVESTIGATOR":

        query = query.filter(
            FIR.assigned_to == current_user.id
        )

    else:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to access FIR records."
        )

    fir = query.first()

    if fir is None:
        raise HTTPException(
            status_code=404,
            detail="FIR not found or access denied."
        )

    return fir


# =========================================================
# FIND OR CREATE PERSON
# =========================================================

def find_or_create_person(
    db: Session,
    person_data: PersonInFIR
) -> Person:

    person_values = person_data.model_dump()

    contact_number = person_values.get("contact_number")
    full_name = person_values["full_name"].strip()

    person = None

    if contact_number:
        person = (
            db.query(Person)
            .filter(
                Person.full_name == full_name,
                Person.contact_number == contact_number
            )
            .first()
        )

    if person:
        return person

    person = Person(**person_values)

    db.add(person)
    db.flush()

    return person


# =========================================================
# AUTOMATIC FIR NUMBER GENERATION
# =========================================================

def get_fir_number_state(
    db: Session,
    year: int | None = None
) -> dict:

    if year is None:
        year = int(
            db.execute(
                text("SELECT YEAR(CURRENT_DATE)")
            ).scalar_one()
        )

    prefix = f"FIR-{year}-"

    last_sequence = db.execute(
        text("""
            SELECT MAX(
                CAST(SUBSTRING_INDEX(fir_number, '-', -1) AS UNSIGNED)
            )
            FROM firs
            WHERE fir_number LIKE :pattern
              AND SUBSTRING_INDEX(fir_number, '-', -1)
                  REGEXP '^[0-9]+$'
        """),
        {"pattern": prefix + "%"}
    ).scalar()

    last_sequence = int(last_sequence or 0)

    last_fir_number = (
        f"{prefix}{last_sequence:04d}"
        if last_sequence > 0 else None
    )

    return {
        "year": year,
        "last_fir_number": last_fir_number,
        "next_fir_number": f"{prefix}{last_sequence + 1:04d}",
        "next_sequence": last_sequence + 1,
    }


@router.get("/next-number")
def get_next_fir_number(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    require_investigator(current_user)

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a police station."
        )

    return get_fir_number_state(db)


# =========================================================
# CREATE FIR + AUTOMATIC PERSON ASSOCIATIONS
# =========================================================

@router.post(
    "",
    response_model=FIRResponse,
    status_code=status.HTTP_201_CREATED
)
def create_fir(
    fir_data: FIRCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    require_investigator(current_user)

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assign the user to a police station before creating FIRs."
        )

    lock_acquired = False
    lock_name = None
    lock_connection = None

    try:

        year = int(
            db.execute(
                text("SELECT YEAR(CURRENT_DATE)")
            ).scalar_one()
        )

        lock_name = f"police_fir_sequence_{year}"

        lock_connection = engine.connect()

        lock_result = lock_connection.execute(
            text("SELECT GET_LOCK(:lock_name, 15)"),
            {"lock_name": lock_name}
        ).scalar()

        lock_connection.commit()

        if lock_result != 1:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="FIR number allocation is busy. Please try registering again."
            )

        lock_acquired = True

        generated_fir_number = get_fir_number_state(
            db,
            year
        )["next_fir_number"]

        fir_values = fir_data.model_dump(
            exclude={
                "fir_number",
                "complainant",
                "suspects",
                "crime_type_id",
                "legal_provision_ids"
            }
        )

        new_fir = FIR(
            **fir_values,
            fir_number=generated_fir_number,
            station_id=current_user.station_id,
            registered_by=current_user.id,
            crime_type_id=fir_data.crime_type_id
        )

        db.add(new_fir)
        db.flush()

        attach_selected_legal_provisions(
            db=db,
            fir_id=new_fir.id,
            crime_type_id=fir_data.crime_type_id,
            legal_provision_ids=fir_data.legal_provision_ids
        )

        # COMPLAINANT

        complainant = find_or_create_person(
            db,
            fir_data.complainant
        )

        db.add(
            FIRPerson(
                fir_id=new_fir.id,
                person_id=complainant.id,
                person_role="COMPLAINANT",
                remarks="Complainant recorded during FIR registration."
            )
        )

        # SUSPECTS

        for suspect_data in fir_data.suspects:

            suspect = find_or_create_person(
                db,
                suspect_data
            )

            existing_link = (
                db.query(FIRPerson)
                .filter(
                    FIRPerson.fir_id == new_fir.id,
                    FIRPerson.person_id == suspect.id,
                    FIRPerson.person_role == "SUSPECT"
                )
                .first()
            )

            if not existing_link:
                db.add(
                    FIRPerson(
                        fir_id=new_fir.id,
                        person_id=suspect.id,
                        person_role="SUSPECT",
                        remarks="Suspect recorded during FIR registration."
                    )
                )

        # AUDIT LOG

        create_audit_log(
            db=db,
            action="FIR_CREATED",
            user_id=current_user.id,
            entity_type="FIR",
            entity_id=new_fir.id,
            description=(
                f"FIR {generated_fir_number} was registered "
                f"at station ID {current_user.station_id}."
            ),
            request=request,
        )

        db.commit()
        db.refresh(new_fir)

        return new_fir

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create FIR and its person associations."
        ) from exc

    finally:

        if lock_connection is not None:

            try:
                if lock_acquired and lock_name:
                    lock_connection.execute(
                        text("SELECT RELEASE_LOCK(:lock_name)"),
                        {"lock_name": lock_name}
                    )
                    lock_connection.commit()

            except Exception:
                pass

            finally:
                lock_connection.close()


# =========================================================
# GET ALL ACCESSIBLE FIRs
# =========================================================

@router.get(
    "",
    response_model=list[FIRResponse]
)
def get_all_firs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    user_role = get_user_role(current_user)

    query = db.query(FIR)

    if user_role == "ADMIN":

        results = (
            db.query(
                FIR,
                Station.station_name.label("station_name")
            )
            .outerjoin(
                Station,
                Station.id == FIR.station_id
            )
            .order_by(FIR.created_at.desc())
            .all()
        )

        fir_list = []

        for fir, station_name in results:
            fir.station_name = station_name
            fir_list.append(fir)

        return fir_list

    elif user_role == "CHIEF_OFFICER":

        if current_user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station."
            )

        query = query.filter(
            FIR.station_id == current_user.station_id
        )

    elif user_role == "INVESTIGATOR":

        query = query.filter(
            FIR.assigned_to == current_user.id
        )

    else:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to view FIR records."
        )

    return query.order_by(
        FIR.created_at.desc()
    ).all()


# =========================================================
# GET COMPLAINANT AND SUSPECTS FOR AN FIR
# =========================================================

@router.get("/{fir_id}/people")
def get_fir_people(
    fir_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    fir = get_accessible_fir(
        db,
        fir_id,
        current_user
    )

    associations = (
        db.query(FIRPerson, Person)
        .join(
            Person,
            FIRPerson.person_id == Person.id
        )
        .filter(
            FIRPerson.fir_id == fir.id
        )
        .all()
    )

    def serialize_person(person):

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
            "description": person.description
        }

    complainant = None
    suspects = []

    for association, person in associations:

        role = getattr(
            association.person_role,
            "value",
            association.person_role
        )

        role = str(role).upper()

        if role == "COMPLAINANT" and complainant is None:
            complainant = serialize_person(person)

        elif role == "SUSPECT":
            suspects.append(serialize_person(person))

    return {
        "fir_id": fir.id,
        "complainant": complainant,
        "suspects": suspects
    }


# =========================================================
# GET FIR BY ID
# =========================================================

@router.get(
    "/{fir_id}",
    response_model=FIRResponse
)
def get_fir(
    fir_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    return get_accessible_fir(
        db,
        fir_id,
        current_user
    )


# =========================================================
# UPDATE FIR
# =========================================================

@router.put(
    "/{fir_id}",
    response_model=FIRResponse
)
def update_fir(
    fir_id: int,
    fir_data: FIRUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    require_investigator(current_user)

    fir = get_accessible_fir(
        db,
        fir_id,
        current_user
    )

    try:

        update_data = fir_data.model_dump(
            exclude_unset=True,
            exclude={
                "crime_type_id",
                "legal_provision_ids"
            }
        )

        for field, value in update_data.items():
            setattr(fir, field, value)

        if "crime_type_id" in fir_data.model_fields_set:
            fir.crime_type_id = fir_data.crime_type_id

        if (
            "legal_provision_ids" in fir_data.model_fields_set
            and fir_data.legal_provision_ids
        ):
            attach_selected_legal_provisions(
                db=db,
                fir_id=fir.id,
                crime_type_id=fir_data.crime_type_id,
                legal_provision_ids=fir_data.legal_provision_ids
            )

        create_audit_log(
            db=db,
            action="FIR_UPDATED",
            user_id=current_user.id,
            entity_type="FIR",
            entity_id=fir.id,
            description=(
                f"FIR {fir.fir_number} details were updated."
            ),
            request=request,
        )

        db.commit()
        db.refresh(fir)

        return fir

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update FIR."
        ) from exc
