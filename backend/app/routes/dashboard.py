
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db

from backend.app.models.fir import FIR, FIRPerson
from backend.app.models.case_link import CaseLink
from backend.app.models.task import Task
from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.models.notification import Notification

from backend.app.security.authentication import get_current_user


router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"],
)


# =========================================================
# CONSTANTS
# =========================================================

ACTIVE_TASK_STATUSES = [
    "CREATED",
    "ASSIGNED",
    "IN_PROGRESS",
    "ON_HOLD",
]

STATION_LEVEL_ROLES = {
    "CHIEF_OFFICER",
    "STATION_OFFICER",
}

SUPPORTED_ROLES = {
    "ADMIN",
    "CHIEF_OFFICER",
    "STATION_OFFICER",
    "INVESTIGATOR",
}


# =========================================================
# ROLE HELPERS
# =========================================================

def get_role_name(user: User) -> str:
    value = getattr(user, "role", "")
    return str(getattr(value, "value", value)).strip().upper()


def require_supported_role(user: User) -> str:
    role = get_role_name(user)

    if role not in SUPPORTED_ROLES:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to access this dashboard.",
        )

    return role


def get_enum_value(value):
    return getattr(value, "value", value)


# =========================================================
# INVESTIGATOR ASSIGNED FIR HELPERS
# =========================================================

def get_investigator_assigned_fir_ids(
    db: Session,
    user: User,
):
    """
    Return unique FIR IDs assigned to the investigator.

    Cancelled tasks do not grant FIR visibility.
    Completed tasks continue to grant visibility.
    """

    return (
        db.query(Task.related_fir_id)
        .filter(
            Task.assigned_to == user.id,
            Task.related_fir_id.isnot(None),
            Task.status != "CANCELLED",
        )
        .distinct()
    )


def get_investigator_registered_fir_count(
    db: Session,
    user: User,
) -> int:

    return (
        db.query(func.count(FIR.id))
        .filter(FIR.registered_by == user.id)
        .scalar()
        or 0
    )


def get_investigator_assigned_fir_count(
    db: Session,
    user: User,
) -> int:

    assigned_fir_ids = get_investigator_assigned_fir_ids(
        db,
        user,
    )

    return (
        db.query(func.count(func.distinct(FIR.id)))
        .filter(FIR.id.in_(assigned_fir_ids))
        .scalar()
        or 0
    )


# =========================================================
# FIR ACCESS SCOPE
# =========================================================

def get_user_fir_query(
    db: Session,
    user: User,
):
    """
    ADMIN:
        All FIRs.

    CHIEF_OFFICER / STATION_OFFICER:
        FIRs belonging to their own station.

    INVESTIGATOR:
        FIRs assigned through non-cancelled tasks only.
    """

    role = get_role_name(user)

    if role == "ADMIN":
        return db.query(FIR)

    if role in STATION_LEVEL_ROLES:

        if user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station.",
            )

        return db.query(FIR).filter(
            FIR.station_id == user.station_id
        )

    if role == "INVESTIGATOR":

        assigned_fir_ids = get_investigator_assigned_fir_ids(
            db,
            user,
        )

        return db.query(FIR).filter(
            FIR.id.in_(assigned_fir_ids)
        )

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to view FIR records.",
    )


# =========================================================
# TASK ACCESS SCOPE
# =========================================================

def get_user_task_query(
    db: Session,
    user: User,
):

    role = get_role_name(user)

    query = db.query(Task)

    if role == "ADMIN":
        return query

    if role in STATION_LEVEL_ROLES:

        if user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station.",
            )

        return query.filter(
            Task.assigned_station_id == user.station_id
        )

    if role == "INVESTIGATOR":

        return query.filter(
            Task.assigned_to == user.id
        )

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to view these tasks.",
    )


# =========================================================
# CASE-LINK ACCESS SCOPE
# =========================================================

def get_user_case_link_query(
    db: Session,
    fir_ids,
):
    """
    Return case links where at least one FIR endpoint
    belongs to the user's authorized FIR scope.
    """

    return db.query(CaseLink).filter(
        or_(
            CaseLink.fir_id_1.in_(fir_ids),
            CaseLink.fir_id_2.in_(fir_ids),
        )
    )


# =========================================================
# STATUS COUNT HELPER
# =========================================================

def count_status(
    query,
    status: str,
) -> int:

    return (
        query
        .filter(FIR.status == status)
        .count()
    )


# =========================================================
# DASHBOARD STATISTICS
# =========================================================

@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    role = require_supported_role(current_user)

    is_admin = role == "ADMIN"
    is_chief = role in STATION_LEVEL_ROLES
    is_investigator = role == "INVESTIGATOR"

    # -----------------------------------------------------
    # FIR ACCESS SCOPE
    # -----------------------------------------------------

    fir_scope_query = get_user_fir_query(
        db,
        current_user,
    )

    total_firs = fir_scope_query.count()

    registered = count_status(
        fir_scope_query,
        "REGISTERED",
    )

    under_investigation = count_status(
        fir_scope_query,
        "UNDER_INVESTIGATION",
    )

    pending = count_status(
        fir_scope_query,
        "PENDING",
    )

    solved = count_status(
        fir_scope_query,
        "SOLVED",
    )

    closed = count_status(
        fir_scope_query,
        "CLOSED",
    )

    # IMPORTANT:
    # Use an explicit SELECT statement instead of
    # .subquery() to avoid SQLAlchemy IN() warnings.

    fir_ids = (
        fir_scope_query
        .with_entities(FIR.id)
        .statement
    )

    # -----------------------------------------------------
    # INVESTIGATOR FIR STATISTICS
    # -----------------------------------------------------

    registered_firs = 0
    assigned_firs = 0

    if is_investigator:

        registered_firs = get_investigator_registered_fir_count(
            db,
            current_user,
        )

        assigned_firs = get_investigator_assigned_fir_count(
            db,
            current_user,
        )

    # -----------------------------------------------------
    # PERSON STATISTICS
    # -----------------------------------------------------

    total_persons = (
        db.query(
            func.count(
                func.distinct(FIRPerson.person_id)
            )
        )
        .filter(
            FIRPerson.fir_id.in_(fir_ids)
        )
        .scalar()
        or 0
    )

    # -----------------------------------------------------
    # STATION AND USER SCOPE
    # -----------------------------------------------------

    if is_admin:

        station_query = db.query(Station)
        user_query = db.query(User)

    elif is_chief:

        station_query = db.query(Station).filter(
            Station.id == current_user.station_id
        )

        user_query = db.query(User).filter(
            User.station_id == current_user.station_id
        )

    else:

        station_query = db.query(Station).filter(
            Station.id == -1
        )

        user_query = db.query(User).filter(
            User.id == current_user.id
        )

    total_stations = station_query.count()

    active_stations = station_query.filter(
        Station.is_active.is_(True)
    ).count()

    # -----------------------------------------------------
    # INVESTIGATOR ACCOUNT STATISTICS
    # -----------------------------------------------------

    active_officers = user_query.filter(
        User.role == "INVESTIGATOR",
        User.is_active.is_(True),
    ).count()

    inactive_officers = user_query.filter(
        User.role == "INVESTIGATOR",
        User.is_active.is_(False),
    ).count()

    # -----------------------------------------------------
    # CHIEF / STATION OFFICER ACCOUNT STATISTICS
    # -----------------------------------------------------

    chief_officers = user_query.filter(
        User.role.in_(list(STATION_LEVEL_ROLES)),
        User.is_active.is_(True),
    ).count()

    inactive_chief_officers = user_query.filter(
        User.role.in_(list(STATION_LEVEL_ROLES)),
        User.is_active.is_(False),
    ).count()

    # -----------------------------------------------------
    # COMBINED OFFICER ACCOUNT STATISTICS
    # -----------------------------------------------------

    officer_accounts_query = user_query.filter(
        User.role.in_([
            "CHIEF_OFFICER",
            "STATION_OFFICER",
            "INVESTIGATOR",
        ])
    )

    active_officer_accounts = officer_accounts_query.filter(
        User.is_active.is_(True)
    ).count()

    inactive_officer_accounts = officer_accounts_query.filter(
        User.is_active.is_(False)
    ).count()

    total_officer_accounts = officer_accounts_query.count()

    # -----------------------------------------------------
    # NOTIFICATION STATISTICS
    # -----------------------------------------------------

    notification_query = db.query(Notification).filter(
        Notification.recipient_user_id == current_user.id
    )

    total_notifications = notification_query.count()

    unread_notifications = notification_query.filter(
        Notification.is_read.is_(False)
    ).count()

    read_notifications = notification_query.filter(
        Notification.is_read.is_(True)
    ).count()

    # -----------------------------------------------------
    # TASK STATISTICS
    # -----------------------------------------------------

    task_query = get_user_task_query(
        db,
        current_user,
    )

    total_tasks = task_query.count()

    created_tasks = task_query.filter(
        Task.status == "CREATED"
    ).count()

    assigned_tasks = task_query.filter(
        Task.status == "ASSIGNED"
    ).count()

    in_progress_tasks = task_query.filter(
        Task.status == "IN_PROGRESS"
    ).count()

    completed_tasks = task_query.filter(
        Task.status == "COMPLETED"
    ).count()

    on_hold_tasks = task_query.filter(
        Task.status == "ON_HOLD"
    ).count()

    cancelled_tasks = task_query.filter(
        Task.status == "CANCELLED"
    ).count()

    overdue_tasks = task_query.filter(
        Task.due_date.isnot(None),
        Task.due_date < datetime.utcnow(),
        Task.status.in_(ACTIVE_TASK_STATUSES),
    ).count()

    # -----------------------------------------------------
    # CASE-LINK STATISTICS
    # -----------------------------------------------------

    link_query = get_user_case_link_query(
        db,
        fir_ids,
    )

    total_links = link_query.count()

    pending_links = link_query.filter(
        CaseLink.review_status == "PENDING"
    ).count()

    accepted_links = link_query.filter(
        CaseLink.review_status == "ACCEPTED"
    ).count()

    rejected_links = link_query.filter(
        CaseLink.review_status == "REJECTED"
    ).count()

    needs_information_links = link_query.filter(
        CaseLink.review_status == "NEEDS_MORE_INFORMATION"
    ).count()

    # -----------------------------------------------------
    # RECENT FIR RECORDS
    # -----------------------------------------------------

    recent_firs = (
        fir_scope_query
        .options(joinedload(FIR.station))
        .order_by(
            FIR.created_at.desc(),
            FIR.id.desc(),
        )
        .limit(5)
        .all()
    )

    recent_records = []

    for fir in recent_firs:

        fir_status = get_enum_value(fir.status)

        fir_priority = get_enum_value(
            getattr(fir, "priority", None)
        )

        recent_records.append({
            "id": fir.id,
            "fir_number": fir.fir_number,
            "title": fir.title,
            "incident_type": fir.incident_type,
            "status": str(fir_status or "UNKNOWN"),
            "priority": str(fir_priority or "NORMAL"),
            "station_name": (
                fir.station.station_name
                if fir.station
                else "Unknown"
            ),
            "created_at": (
                fir.created_at.isoformat()
                if fir.created_at
                else None
            ),
        })

    # -----------------------------------------------------
    # CURRENT USER STATION
    # -----------------------------------------------------

    station = None

    if current_user.station_id is not None:

        station = (
            db.query(Station)
            .filter(
                Station.id == current_user.station_id
            )
            .first()
        )

    # -----------------------------------------------------
    # ROLE PERMISSIONS
    # -----------------------------------------------------

    can_cross_station = role in {
        "CHIEF_OFFICER",
        "INVESTIGATOR",
    }

    can_access_court_tracking = role in {
        "CHIEF_OFFICER",
        "INVESTIGATOR",
    }

    # -----------------------------------------------------
    # DASHBOARD RESPONSE
    # -----------------------------------------------------

    return {

        "status": "success",

        "user": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "role": role,
            "station_id": current_user.station_id,
            "station_name": (
                station.station_name
                if station
                else None
            ),
        },

        "permissions": {
            "view_all_stations": is_admin,
            "manage_stations": is_admin,
            "manage_all_officers": is_admin,

            "manage_station_officers": is_chief,

            "view_station_firs": is_admin or is_chief,
            "view_assigned_firs": is_investigator,

            "view_district_reports": is_admin,
            "view_station_reports": is_chief,

            "view_personal_tasks": is_investigator,

            "cross_station_coordination": can_cross_station,
            "court_tracking": can_access_court_tracking,
        },

        "overview": {

            "total_stations": total_stations,
            "active_stations": active_stations,

            "chief_officers": chief_officers,
            "inactive_chief_officers": inactive_chief_officers,

            "active_officers": active_officers,
            "inactive_officers": inactive_officers,

            "total_officer_accounts": total_officer_accounts,
            "active_officer_accounts": active_officer_accounts,
            "inactive_officer_accounts": inactive_officer_accounts,

            "total_firs": total_firs,

            "registered_firs": registered_firs,
            "assigned_firs": assigned_firs,

            "registered": registered,
            "under_investigation": under_investigation,
            "pending": pending,
            "solved": solved,
            "closed": closed,

            "total_persons": total_persons,

            "total_tasks": total_tasks,
            "overdue_tasks": overdue_tasks,

            "total_notifications": total_notifications,
            "unread_notifications": unread_notifications,

            "total_case_links": total_links,
            "pending_case_links": pending_links,
        },

        "firs": {
            "total": total_firs,
            "registered": registered,
            "under_investigation": under_investigation,
            "pending": pending,
            "solved": solved,
            "closed": closed,
        },

        "case_links": {
            "total": total_links,
            "pending_review": pending_links,
            "accepted": accepted_links,
            "rejected": rejected_links,
            "needs_more_information": needs_information_links,
        },

        "tasks": {
            "total": total_tasks,
            "created": created_tasks,
            "assigned": assigned_tasks,
            "in_progress": in_progress_tasks,
            "completed": completed_tasks,
            "on_hold": on_hold_tasks,
            "cancelled": cancelled_tasks,
            "overdue": overdue_tasks,
        },

        "notifications": {
            "total": total_notifications,
            "unread": unread_notifications,
            "read": read_notifications,
        },

        "recent_firs": recent_records,

        "generated_at": datetime.utcnow().isoformat(),
    }


# =========================================================
# STATION-WISE FIR BREAKDOWN
# =========================================================

@router.get("/station-breakdown")
def get_station_fir_breakdown(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    role = require_supported_role(current_user)

    if role == "INVESTIGATOR":
        raise HTTPException(
            status_code=403,
            detail="Station-wise FIR statistics are not available for investigators.",
        )

    query = db.query(
        Station.id.label("station_id"),
        Station.station_code,
        Station.station_name,
        Station.district,
        Station.is_active,
        func.count(FIR.id).label("total_firs"),
    ).outerjoin(
        FIR,
        FIR.station_id == Station.id,
    )

    # ADMIN: ALL STATIONS
    # CHIEF / STATION OFFICER: OWN STATION

    if role in STATION_LEVEL_ROLES:

        if current_user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station.",
            )

        query = query.filter(
            Station.id == current_user.station_id
        )

    records = (
        query
        .group_by(
            Station.id,
            Station.station_code,
            Station.station_name,
            Station.district,
            Station.is_active,
        )
        .order_by(
            Station.station_name.asc()
        )
        .all()
    )

    return {
        "status": "success",
        "total_stations": len(records),

        "items": [
            {
                "station_id": row.station_id,
                "station_code": row.station_code,
                "station_name": row.station_name,
                "district": row.district,
                "is_active": bool(row.is_active),
                "total_firs": int(row.total_firs or 0),
            }
            for row in records
        ],
    }
