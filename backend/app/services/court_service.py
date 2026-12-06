
from datetime import date
from enum import Enum

from sqlalchemy.orm import Session
from sqlalchemy import func

from fastapi import HTTPException, status

from backend.app.models.court import (
    CourtCase,
    CourtCaseFIR,
    CourtHearing,
    CourtDocument,
    CourtAttendance,
    CourtCaseHistory,
)

from backend.app.models.fir import FIR
from backend.app.services.audit_service import create_audit_log

# =========================================================
# COMMON HELPERS
# =========================================================

def get_user_role(user):
    return str(getattr(user, "role", "")).upper()


def is_admin(user):
    return get_user_role(user) == "ADMIN"


def is_station_officer(user):
    return get_user_role(user) == "STATION_OFFICER"


def is_investigator(user):
    return get_user_role(user) == "INVESTIGATOR"


def is_authorized_station_user(user):
    return is_admin(user) or is_station_officer(user)


def require_case_create_permission(user):
    if not is_authorized_station_user(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to create court cases.",
        )


def require_case_manage_permission(user):
    if not is_authorized_station_user(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to manage court records.",
        )


def json_safe(value):
    if isinstance(value, Enum):
        return value.value

    if hasattr(value, "isoformat"):
        return value.isoformat()

    if isinstance(value, dict):
        return {
            key: json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]

    return value


def write_history(
    db: Session,
    court_case_id: int,
    action_type: str,
    description: str,
    user_id: int | None,
    previous_values: dict | None = None,
    new_values: dict | None = None,
):
    history = CourtCaseHistory(
        court_case_id=court_case_id,
        action_type=action_type,
        description=description,
        previous_values=json_safe(previous_values),
        new_values=json_safe(new_values),
        performed_by=user_id,
    )

    db.add(history)

    create_audit_log(
        db=db,
        action=action_type,
        user_id=user_id,
        entity_type="COURT_CASE",
        entity_id=court_case_id,
        description=description,
    )

    return history

def commit_and_refresh(db: Session, instance):
    try:
        db.commit()
        db.refresh(instance)
        return instance
    except Exception:
        db.rollback()
        raise


# =========================================================
# ACCESS CONTROL
# =========================================================

def accessible_cases_query(db: Session, user):
    query = db.query(CourtCase)

    if is_admin(user):
        return query

    station_id = getattr(user, "station_id", None)

    if not station_id:
        return query.filter(CourtCase.id == -1)

    query = query.filter(
        CourtCase.station_id == station_id
    )

    if is_station_officer(user):
        return query

    if is_investigator(user):
        assigned_case_ids = (
            db.query(CourtCaseFIR.court_case_id)
            .join(
                FIR,
                FIR.id == CourtCaseFIR.fir_id,
            )
            .filter(
                FIR.assigned_to == user.id,
                FIR.station_id == station_id,
            )
            .subquery()
        )

        return query.filter(
            CourtCase.id.in_(assigned_case_ids)
        ).distinct()

    return query.filter(CourtCase.id == -1)


def get_accessible_case(
    db: Session,
    user,
    court_case_id: int,
):
    court_case = (
        accessible_cases_query(db, user)
        .filter(CourtCase.id == court_case_id)
        .first()
    )

    if court_case is None:
        raise HTTPException(
            status_code=404,
            detail="Court case not found or access denied.",
        )

    return court_case


def get_accessible_hearing(
    db: Session,
    user,
    hearing_id: int,
):
    hearing = (
        db.query(CourtHearing)
        .filter(CourtHearing.id == hearing_id)
        .first()
    )

    if hearing is None:
        raise HTTPException(
            status_code=404,
            detail="Hearing not found.",
        )

    get_accessible_case(
        db,
        user,
        hearing.court_case_id,
    )

    return hearing


def get_accessible_attendance(
    db: Session,
    user,
    attendance_id: int,
):
    attendance = (
        db.query(CourtAttendance)
        .filter(CourtAttendance.id == attendance_id)
        .first()
    )

    if attendance is None:
        raise HTTPException(
            status_code=404,
            detail="Attendance record not found.",
        )

    get_accessible_case(
        db,
        user,
        attendance.court_case_id,
    )

    return attendance


# =========================================================
# FIR VALIDATION
# =========================================================

def validate_firs(
    db: Session,
    user,
    fir_ids: list[int],
):
    unique_ids = list(dict.fromkeys(fir_ids))

    if not unique_ids:
        raise HTTPException(
            status_code=400,
            detail="At least one FIR is required.",
        )

    firs = (
        db.query(FIR)
        .filter(FIR.id.in_(unique_ids))
        .all()
    )

    if len(firs) != len(unique_ids):
        raise HTTPException(
            status_code=404,
            detail="One or more FIR records were not found.",
        )

    if is_admin(user):
        return firs

    if not (is_station_officer(user) or is_investigator(user)):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access these FIR records.",
        )

    station_id = getattr(user, "station_id", None)

    if not station_id:
        raise HTTPException(
            status_code=403,
            detail="Your account is not linked to a police station.",
        )

    for fir in firs:
        if fir.station_id != station_id:
            raise HTTPException(
                status_code=403,
                detail="You cannot use an FIR from another station.",
            )

        if (
            is_investigator(user)
            and fir.assigned_to != user.id
        ):
            raise HTTPException(
                status_code=403,
                detail="You can only use FIRs assigned to you.",
            )

    return firs


def add_firs_to_case(
    db: Session,
    court_case: CourtCase,
    fir_ids: list[int],
    user,
):
    firs = validate_firs(db, user, fir_ids)

    existing_ids = {
        row.fir_id
        for row in (
            db.query(CourtCaseFIR)
            .filter(
                CourtCaseFIR.court_case_id == court_case.id
            )
            .all()
        )
    }

    added_ids = []

    for fir in firs:
        if fir.id in existing_ids:
            continue

        db.add(
            CourtCaseFIR(
                court_case_id=court_case.id,
                fir_id=fir.id,
                added_by=user.id,
            )
        )

        added_ids.append(fir.id)

    if added_ids:
        write_history(
            db=db,
            court_case_id=court_case.id,
            action_type="FIR_MAPPED",
            description="FIR records mapped to court case.",
            user_id=user.id,
            new_values={"fir_ids": added_ids},
        )

    return added_ids


# =========================================================
# COURT CASE OPERATIONS
# =========================================================

def create_court_case(
    db: Session,
    user,
    payload,
):
    require_case_create_permission(user)

    firs = validate_firs(
        db,
        user,
        payload.fir_ids,
    )

    station_ids = {
        fir.station_id
        for fir in firs
    }

    if not is_admin(user) and len(station_ids) != 1:
        raise HTTPException(
            status_code=403,
            detail=(
                "A station user cannot create a court case "
                "using FIRs from multiple stations."
            ),
        )

    if is_admin(user):
        station_id = firs[0].station_id
    else:
        station_id = user.station_id

    data = payload.model_dump(
        exclude={"fir_ids"}
    )

    court_case = CourtCase(
        **data,
        station_id=station_id,
        created_by=user.id,
    )

    try:
        db.add(court_case)
        db.flush()

        for fir in firs:
            db.add(
                CourtCaseFIR(
                    court_case_id=court_case.id,
                    fir_id=fir.id,
                    added_by=user.id,
                )
            )

        write_history(
            db,
            court_case.id,
            "COURT_CASE_CREATED",
            "Court case created.",
            user.id,
            new_values={
                "case_number": court_case.case_number,
                "fir_ids": [fir.id for fir in firs],
            },
        )

        db.commit()
        db.refresh(court_case)

        return court_case

    except Exception:
        db.rollback()
        raise


def list_court_cases(db: Session, user):
    cases = (
        accessible_cases_query(db, user)
        .order_by(CourtCase.created_at.desc())
        .all()
    )

    result = []

    for case in cases:
        fir_rows = (
            db.query(CourtCaseFIR)
            .filter(
                CourtCaseFIR.court_case_id == case.id
            )
            .all()
        )

        next_hearing = (
            db.query(CourtHearing)
            .filter(
                CourtHearing.court_case_id == case.id,
                CourtHearing.hearing_status == "SCHEDULED",
                CourtHearing.hearing_date >= date.today(),
            )
            .order_by(
                CourtHearing.hearing_date.asc()
            )
            .first()
        )

        result.append({
            "id": case.id,
            "case_number": case.case_number,
            "case_title": case.case_title,
            "court_name": case.court_name,
            "court_type": case.court_type,
            "case_status": case.case_status,
            "final_outcome": case.final_outcome,
            "filing_date": case.filing_date,
            "station_id": case.station_id,
            "fir_ids": [
                row.fir_id for row in fir_rows
            ],
            "next_hearing_date": (
                next_hearing.hearing_date
                if next_hearing else None
            ),
        })

    return result


def update_court_case(
    db: Session,
    user,
    court_case_id: int,
    payload,
):
    court_case = get_accessible_case(
        db,
        user,
        court_case_id,
    )

    require_case_manage_permission(user)

    changes = payload.model_dump(
        exclude_unset=True
    )

    previous_values = {}
    new_values = {}

    for field, value in changes.items():
        if value is None:
            continue

        old_value = getattr(court_case, field)

        if old_value != value:
            previous_values[field] = json_safe(old_value)
            new_values[field] = json_safe(value)

            setattr(court_case, field, value)

    if new_values:
        court_case.updated_by = user.id

        write_history(
            db,
            court_case.id,
            "COURT_CASE_UPDATED",
            "Court case details updated.",
            user.id,
            previous_values=previous_values,
            new_values=new_values,
        )

    return commit_and_refresh(db, court_case)


def map_firs_to_case(
    db: Session,
    user,
    court_case_id: int,
    fir_ids: list[int],
):
    court_case = get_accessible_case(
        db,
        user,
        court_case_id,
    )

    require_case_manage_permission(user)

    try:
        added_ids = add_firs_to_case(
            db,
            court_case,
            fir_ids,
            user,
        )

        if added_ids:
            write_history(
                db=db,
                court_case_id=court_case.id,
                action_type="COURT_FIRS_MAPPED",
                description="FIR records mapped to court case.",
                user_id=getattr(user, "id", None),
                new_values={
                    "fir_ids": added_ids,
                },
            )

        db.commit()

        return {
            "court_case_id": court_case.id,
            "added_fir_ids": added_ids,
            "message": "FIR mapping completed.",
        }

    except Exception:
        db.rollback()
        raise

# =========================================================
# HEARING OPERATIONS
# =========================================================

def next_hearing_number(
    db: Session,
    court_case_id: int,
):
    current = (
        db.query(func.max(CourtHearing.hearing_number))
        .filter(
            CourtHearing.court_case_id == court_case_id
        )
        .scalar()
    )

    return (current or 0) + 1


def create_hearing(
    db: Session,
    user,
    court_case_id: int,
    payload,
):
    court_case = get_accessible_case(
        db,
        user,
        court_case_id,
    )

    require_case_manage_permission(user)

    data = payload.model_dump()

    try:
        hearing = CourtHearing(
            court_case_id=court_case.id,
            hearing_number=next_hearing_number(
                db,
                court_case.id,
            ),
            created_by=user.id,
            **data,
        )

        db.add(hearing)
        db.flush()

        write_history(
            db,
            court_case.id,
            "HEARING_CREATED",
            "New court hearing scheduled.",
            user.id,
            new_values={
                "hearing_id": hearing.id,
                "hearing_date": hearing.hearing_date.isoformat(),
                "hearing_purpose": hearing.hearing_purpose,
            },
        )

        db.commit()
        db.refresh(hearing)

        return hearing

    except Exception:
        db.rollback()
        raise


def list_hearings(
    db: Session,
    user,
    court_case_id: int,
):
    get_accessible_case(
        db,
        user,
        court_case_id,
    )

    return (
        db.query(CourtHearing)
        .filter(
            CourtHearing.court_case_id == court_case_id
        )
        .order_by(
            CourtHearing.hearing_date.desc()
        )
        .all()
    )


def update_hearing(
    db: Session,
    user,
    hearing_id: int,
    payload,
):
    hearing = get_accessible_hearing(
        db,
        user,
        hearing_id,
    )

    require_case_manage_permission(user)

    changes = payload.model_dump(
        exclude_unset=True
    )

    previous_values = {}
    new_values = {}

    for field, value in changes.items():
        if value is None:
            continue

        old_value = getattr(hearing, field)

        if old_value != value:
            previous_values[field] = json_safe(old_value)
            new_values[field] = json_safe(value)

            setattr(hearing, field, value)

    if new_values:
        hearing.updated_by = user.id

        write_history(
            db,
            hearing.court_case_id,
            "HEARING_UPDATED",
            "Court hearing updated.",
            user.id,
            previous_values=previous_values,
            new_values=new_values,
        )

    return commit_and_refresh(db, hearing)


# =========================================================
# ATTENDANCE OPERATIONS
# =========================================================

def create_attendance(
    db: Session,
    user,
    court_case_id: int,
    payload,
):
    get_accessible_case(
        db,
        user,
        court_case_id,
    )

    require_case_manage_permission(user)

    hearing = (
        db.query(CourtHearing)
        .filter(
            CourtHearing.id == payload.hearing_id,
            CourtHearing.court_case_id == court_case_id,
        )
        .first()
    )

    if hearing is None:
        raise HTTPException(
            status_code=404,
            detail="Hearing does not belong to this court case.",
        )

    data = payload.model_dump()

    try:
        attendance = CourtAttendance(
            court_case_id=court_case_id,
            recorded_by=user.id,
            **data,
        )

        db.add(attendance)

        write_history(
            db,
            court_case_id,
            "ATTENDANCE_RECORDED",
            "Participant attendance recorded.",
            user.id,
            new_values={
                "hearing_id": hearing.id,
                "participant_name": attendance.participant_name,
                "attendance_status": attendance.attendance_status,
            },
        )

        db.commit()
        db.refresh(attendance)

        return attendance

    except Exception:
        db.rollback()
        raise


def list_attendance(
    db: Session,
    user,
    court_case_id: int,
):
    get_accessible_case(
        db,
        user,
        court_case_id,
    )

    return (
        db.query(CourtAttendance)
        .filter(
            CourtAttendance.court_case_id == court_case_id
        )
        .order_by(
            CourtAttendance.recorded_at.desc()
        )
        .all()
    )


def update_attendance(
    db: Session,
    user,
    attendance_id: int,
    payload,
):
    attendance = get_accessible_attendance(
        db,
        user,
        attendance_id,
    )

    require_case_manage_permission(user)

    changes = payload.model_dump(
        exclude_unset=True
    )

    previous_values = {}
    new_values = {}

    for field, value in changes.items():
        if value is None:
            continue

        old_value = getattr(attendance, field)

        if old_value != value:
            previous_values[field] = json_safe(old_value)
            new_values[field] = json_safe(value)

            setattr(attendance, field, value)

    if new_values:
        write_history(
            db,
            attendance.court_case_id,
            "ATTENDANCE_UPDATED",
            "Attendance record updated.",
            user.id,
            previous_values=previous_values,
            new_values=new_values,
        )

    return commit_and_refresh(db, attendance)


# =========================================================
# DOCUMENT OPERATIONS
# =========================================================

def list_documents(
    db: Session,
    user,
    court_case_id: int,
):
    get_accessible_case(
        db,
        user,
        court_case_id,
    )

    return (
        db.query(CourtDocument)
        .filter(
            CourtDocument.court_case_id == court_case_id
        )
        .order_by(
            CourtDocument.uploaded_at.desc()
        )
        .all()
    )


# =========================================================
# TIMELINE
# =========================================================

def get_case_timeline(
    db: Session,
    user,
    court_case_id: int,
):
    court_case = get_accessible_case(
        db,
        user,
        court_case_id,
    )

    history = (
        db.query(CourtCaseHistory)
        .filter(
            CourtCaseHistory.court_case_id == court_case.id
        )
        .order_by(
            CourtCaseHistory.performed_at.desc()
        )
        .all()
    )

    hearings = (
        db.query(CourtHearing)
        .filter(
            CourtHearing.court_case_id == court_case.id
        )
        .order_by(
            CourtHearing.hearing_date.desc()
        )
        .all()
    )

    timeline = []

    for item in history:
        timeline.append({
            "event_type": "HISTORY",
            "event": item.action_type,
            "description": item.description,
            "event_date": item.performed_at,
        })

    for item in hearings:
        timeline.append({
            "event_type": "HEARING",
            "event": item.hearing_status,
            "description": item.hearing_purpose,
            "event_date": item.hearing_date,
        })

    timeline.sort(
        key=lambda item: str(item["event_date"]),
        reverse=True,
    )

    return timeline


# =========================================================
# DASHBOARD
# =========================================================

def get_court_dashboard(
    db: Session,
    user,
):
    cases_query = accessible_cases_query(
        db,
        user,
    )

    total_cases = cases_query.count()

    pending_cases = cases_query.filter(
        CourtCase.case_status.in_([
            "PENDING_FILING",
            "FILED",
            "UNDER_TRIAL",
        ])
    ).count()

    disposed_cases = cases_query.filter(
        CourtCase.case_status == "DISPOSED"
    ).count()

    case_ids = (
        accessible_cases_query(db, user)
        .with_entities(CourtCase.id)
        .subquery()
    )

    today = date.today()

    upcoming_hearings = (
        db.query(CourtHearing)
        .filter(
            CourtHearing.court_case_id.in_(case_ids),
            CourtHearing.hearing_status == "SCHEDULED",
            CourtHearing.hearing_date > today,
        )
        .count()
    )

    today_hearings = (
        db.query(CourtHearing)
        .filter(
            CourtHearing.court_case_id.in_(case_ids),
            CourtHearing.hearing_status == "SCHEDULED",
            CourtHearing.hearing_date == today,
        )
        .count()
    )

    return {
        "total_cases": total_cases,
        "pending_cases": pending_cases,
        "disposed_cases": disposed_cases,
        "upcoming_hearings": upcoming_hearings,
        "today_hearings": today_hearings,
    }
