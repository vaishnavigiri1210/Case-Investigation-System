
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

# from fastapi import HTTPException, logger, status
import logging

from fastapi import HTTPException, status


logger = logging.getLogger(__name__)
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.task import Task
from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.models.fir import FIR
from backend.app.models.case_link import CaseLink

from backend.app.schemas.task import TaskCreate, TaskUpdate

from backend.app.services.audit_service import create_audit_log
from backend.app.services.notification_service import create_notification
from backend.app.services.investigator_allocation import (
    run_investigator_allocation,
)


# ============================================================
# CONSTANTS
# ============================================================

VALID_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "URGENT"}

VALID_STATUSES = {
    "CREATED",
    "ASSIGNED",
    "IN_PROGRESS",
    "COMPLETED",
    "ON_HOLD",
    "CANCELLED",
}

MANAGEMENT_ROLES = {
    "ADMIN",
    "STATION_OFFICER",
    "CHIEF_OFFICER",
}

ACTIVE_TASK_STATUSES = {
    "CREATED",
    "ASSIGNED",
    "IN_PROGRESS",
    "ON_HOLD",
}

CLOSED_TASK_STATUSES = {
    "COMPLETED",
    "CANCELLED",
}

ALLOWED_STATUS_TRANSITIONS = {
    "CREATED": {"ASSIGNED", "ON_HOLD", "CANCELLED"},
    "ASSIGNED": {"IN_PROGRESS", "ON_HOLD", "CANCELLED"},
    "IN_PROGRESS": {"COMPLETED", "ON_HOLD"},
    "ON_HOLD": {"ASSIGNED", "IN_PROGRESS", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}

DEFAULT_DURATION = {
    "min_duration_days": Decimal("1.00"),
    "estimated_duration_days": Decimal("2.00"),
    "max_duration_days": Decimal("4.00"),
}


# ============================================================
# GENERAL HELPERS
# ============================================================

def get_role(user: User) -> str:
    role = getattr(user, "role", None)

    if hasattr(role, "value"):
        role = role.value

    role = str(role or "").upper()

    if role == "STATION_OFFICER" and getattr(
        user, "is_chief_officer", False
    ):
        return "CHIEF_OFFICER"

    return role


def get_current_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_datetime(value):
    if value is None:
        return None

    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    return value


def get_schema_data(schema):
    if schema is None:
        return {}

    if isinstance(schema, dict):
        return dict(schema)

    if hasattr(schema, "model_dump"):
        return schema.model_dump(exclude_unset=True)

    if hasattr(schema, "dict"):
        return schema.dict(exclude_unset=True)

    return {}


def get_model_columns(model):
    return {
        column.key
        for column in model.__table__.columns
    }


def get_task_model_columns():
    return get_model_columns(Task)


def get_optional_task_values(values):
    """
    Include only fields actually available in the Task model.
    """

    supported = get_task_model_columns()

    optional_fields = {
        "task_category",
        "generation_source",
        "generation_key",
        "generation_status",
        "required_skill",
        "min_duration_days",
        "estimated_duration_days",
        "max_duration_days",
        "priority_score",
    }

    return {
        key: value
        for key, value in values.items()
        if key in optional_fields and key in supported
    }


def decimal_value(value):
    if value is None:
        return None

    return Decimal(str(value))


def ensure_management_permission(current_user):
    if get_role(current_user) not in MANAGEMENT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to manage tasks.",
        )


def ensure_station_assigned(current_user):
    if get_role(current_user) != "ADMIN":
        if not getattr(current_user, "station_id", None):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is not assigned to a police station.",
            )


def ensure_station_scope(current_user, station_id):
    if get_role(current_user) == "ADMIN":
        return

    ensure_station_assigned(current_user)

    if current_user.station_id != station_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access tasks outside your police station.",
        )


def ensure_task_access(task, current_user):
    role = get_role(current_user)

    if role == "ADMIN":
        return

    if role in {"STATION_OFFICER", "CHIEF_OFFICER"}:
        ensure_station_scope(
            current_user,
            task.assigned_station_id,
        )
        return

    if role == "INVESTIGATOR":
        if task.assigned_to != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can access only tasks assigned to you.",
            )
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not authorized to access this task.",
    )


def get_accessible_task_query(db, current_user):
    role = get_role(current_user)

    query = db.query(Task)

    if role == "ADMIN":
        return query

    if role in {"STATION_OFFICER", "CHIEF_OFFICER"}:
        ensure_station_assigned(current_user)
        return query.filter(
            Task.assigned_station_id == current_user.station_id
        )

    if role == "INVESTIGATOR":
        return query.filter(
            Task.assigned_to == current_user.id
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not authorized to access tasks.",
    )


# ============================================================
# AUDIT AND NOTIFICATIONS
# ============================================================

def record_task_audit(
    db,
    action,
    current_user,
    task,
    description,
):
    create_audit_log(
        db=db,
        action=action,
        user_id=current_user.id,
        entity_type="TASK",
        entity_id=task.id,
        description=description,
    )


def get_notification_priority(task_priority):
    mapping = {
        "LOW": "LOW",
        "MEDIUM": "NORMAL",
        "HIGH": "HIGH",
        "URGENT": "URGENT",
    }

    return mapping.get(task_priority, "NORMAL")


def send_task_notification(
    db,
    recipient_user_id,
    task,
    current_user,
    notification_type,
    title,
    message,
):
    if not recipient_user_id:
        return

    create_notification(
        db=db,
        recipient_user_id=recipient_user_id,
        station_id=task.assigned_station_id,
        created_by=current_user.id,
        notification_type=notification_type,
        title=title,
        message=message,
        related_entity_type="TASK",
        related_entity_id=task.id,
        priority=get_notification_priority(task.priority),
    )


def notify_assigned_investigator(db, task, current_user):
    if not task.assigned_to:
        return

    send_task_notification(
        db=db,
        recipient_user_id=task.assigned_to,
        task=task,
        current_user=current_user,
        notification_type="TASK_ASSIGNED",
        title="New Task Assigned",
        message=(
            f"Task '{task.task_title}' has been assigned to you."
        ),
    )


# ============================================================
# VALIDATION
# ============================================================

def validate_task_durations(
    min_duration_days=None,
    estimated_duration_days=None,
    max_duration_days=None,
):
    values = {
        "min_duration_days": decimal_value(min_duration_days),
        "estimated_duration_days": decimal_value(
            estimated_duration_days
        ),
        "max_duration_days": decimal_value(max_duration_days),
    }

    supplied = [
        value
        for value in values.values()
        if value is not None
    ]

    for value in supplied:
        if value <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Task duration values must be greater than zero.",
            )

    minimum = values["min_duration_days"]
    estimate = values["estimated_duration_days"]
    maximum = values["max_duration_days"]

    if minimum is not None and estimate is not None:
        if minimum > estimate:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Minimum duration cannot exceed estimated duration.",
            )

    if estimate is not None and maximum is not None:
        if estimate > maximum:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Estimated duration cannot exceed maximum duration.",
            )

    if minimum is not None and maximum is not None:
        if minimum > maximum:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Minimum duration cannot exceed maximum duration.",
            )

    return values


def validate_priority(priority):
    priority = str(priority or "MEDIUM").upper()

    if priority not in VALID_PRIORITIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid task priority.",
        )

    return priority


def validate_assignment(db, assigned_station_id, assigned_to):
    station = (
        db.query(Station)
        .filter(Station.id == assigned_station_id)
        .first()
    )

    if not station or not getattr(station, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected police station is invalid or inactive.",
        )

    if assigned_to is None:
        return

    investigator = (
        db.query(User)
        .filter(User.id == assigned_to)
        .first()
    )

    if not investigator or not getattr(
        investigator, "is_active", True
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected investigator is invalid or inactive.",
        )

    if get_role(investigator) != "INVESTIGATOR":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tasks can only be assigned to investigators.",
        )

    if investigator.station_id != assigned_station_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Investigator must belong to the task's station.",
        )


def get_case_link_firs(db, case_link_id):
    link = (
        db.query(CaseLink)
        .filter(CaseLink.id == case_link_id)
        .first()
    )

    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Related case link was not found.",
        )

    fir_1 = (
        db.query(FIR)
        .filter(FIR.id == link.fir_id_1)
        .first()
    )

    fir_2 = (
        db.query(FIR)
        .filter(FIR.id == link.fir_id_2)
        .first()
    )

    if not fir_1 or not fir_2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or both FIR records linked to this case link are unavailable.",
        )

    return link, fir_1, fir_2


def is_cross_station_coordination_task(task_category):
    return str(task_category or "").upper() in {
        "CROSS_STATION_COORDINATION",
        "CROSS_STATION",
        "CASE_LINK_VERIFICATION",
    }


def validate_related_records(
    db,
    related_fir_id,
    related_case_link_id,
    assigned_station_id,
    current_user,
    task_category=None,
):
    if related_fir_id:
        fir = (
            db.query(FIR)
            .filter(FIR.id == related_fir_id)
            .first()
        )

        if not fir:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Related FIR was not found.",
            )

        if fir.station_id != assigned_station_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Related FIR must belong to the selected task station.",
            )

    if related_case_link_id:
        link, fir_1, fir_2 = get_case_link_firs(
            db,
            related_case_link_id,
        )

        if fir_1.station_id != fir_2.station_id:
            if not is_cross_station_coordination_task(task_category):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cross-station case links require a cross-station coordination task category.",
                )

        allowed_stations = {
            fir_1.station_id,
            fir_2.station_id,
        }

        if assigned_station_id not in allowed_stations:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Task station must match one of the linked FIR stations.",
            )

    ensure_station_scope(current_user, assigned_station_id)


def validate_due_date(due_date):
    due_date = normalize_datetime(due_date)

    if due_date and due_date < get_current_utc_naive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Due date cannot be in the past.",
        )

    return due_date


# ============================================================
# TASK RETRIEVAL
# ============================================================

def enrich_task_response(db, task):
    """
    Attach station and investigator information for task responses.
    Does not change task assignment or task status.
    """

    station = (
        db.query(Station)
        .filter(Station.id == task.assigned_station_id)
        .first()
    )

    investigator = None

    if task.assigned_to:
        investigator = (
            db.query(User)
            .filter(User.id == task.assigned_to)
            .first()
        )

    task.station_id = task.assigned_station_id
    task.station_name = (
        station.station_name if station else None
    )

    task.assigned_investigator = (
        {
            "id": investigator.id,
            "full_name": investigator.full_name,
            "email": investigator.email,
        }
        if investigator else None
    )

    return task


def get_task_by_id(db, task_id, current_user):
    task = (
        get_accessible_task_query(db, current_user)
        .filter(Task.id == task_id)
        .first()
    )

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )

    return enrich_task_response(db, task)




def get_tasks(db, current_user, skip=0, limit=100):
    if skip < 0:
        skip = 0

    limit = max(1, min(int(limit), 500))

    query = get_accessible_task_query(db, current_user)

    total = query.count()

    items = (
        query
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    items = [
        enrich_task_response(db, task)
        for task in items
    ]

    return {
        "total": total,
        "items": items,
    }


# ============================================================
# MANUAL TASK CREATION
# ============================================================

def create_task(db, task_data, current_user):
    """Create a task and immediately run automatic investigator allocation."""

    ensure_management_permission(current_user)

    values = get_schema_data(task_data)

    task_title = str(values.get("task_title") or "").strip()

    if len(task_title) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Task title must contain at least 3 characters.",
        )

    assigned_station_id = values.get("assigned_station_id")

    if not assigned_station_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Task station is required.",
        )

    ensure_station_scope(current_user, assigned_station_id)

    if values.get("assigned_to") is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Investigator is assigned automatically.",
        )

    required_skill = str(
        values.get("required_skill") or ""
    ).strip().upper()

    if not required_skill:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Required skill is necessary for automatic allocation.",
        )

    task_category = str(
        values.get("task_category") or "GENERAL"
    ).strip().upper()

    priority = validate_priority(
        values.get("priority", "MEDIUM")
    )

    durations = validate_task_durations(
        values.get("min_duration_days"),
        values.get("estimated_duration_days"),
        values.get("max_duration_days"),
    )

    due_date = validate_due_date(values.get("due_date"))

    validate_related_records(
        db=db,
        related_fir_id=values.get("related_fir_id"),
        related_case_link_id=values.get("related_case_link_id"),
        assigned_station_id=assigned_station_id,
        current_user=current_user,
        task_category=task_category,
    )

    validate_assignment(
        db,
        assigned_station_id,
        None,
    )

    task_values = {
        "task_title": task_title,
        "task_description": values.get("task_description"),
        "related_fir_id": values.get("related_fir_id"),
        "related_case_link_id": values.get("related_case_link_id"),
        "assigned_station_id": assigned_station_id,
        "assigned_to": None,
        "created_by": current_user.id,
        "priority": priority,
        "status": "CREATED",
        "due_date": due_date,
    }

    task_values.update(
        get_optional_task_values({
            "task_category": task_category,
            "generation_source": "MANUAL",
            "generation_key": None,
            "generation_status": None,
            "required_skill": required_skill,
            "min_duration_days": durations["min_duration_days"],
            "estimated_duration_days": durations["estimated_duration_days"],
            "max_duration_days": durations["max_duration_days"],
            "priority_score": Decimal("0.00"),
        })
    )

    task = Task(**task_values)

    try:
        db.add(task)
        db.flush()

        record_task_audit(
            db,
            "TASK_CREATED",
            current_user,
            task,
            f"Manual task created: {task.task_title}",
        )

        # Save task first so the allocator can find it.
        db.commit()
        db.refresh(task)

    except Exception:
        db.rollback()
        raise

    # Immediately allocate the newly created task.
    try:
        allocation_result = run_investigator_allocation(
            db=db,
            optimizer_user=current_user,
            task_ids=[task.id],
        )

        db.refresh(task)

        task.auto_allocation = allocation_result

        # Notify the investigator if allocation succeeded.
        if task.assigned_to:
            try:
                notify_assigned_investigator(
                    db,
                    task,
                    current_user,
                )
                db.commit()
                db.refresh(task)
            except Exception:
                db.rollback()
                logger.exception(
                    "Task assignment notification failed for task %s",
                    task.id,
                )
                db.refresh(task)

        return task

    except Exception as exc:
        logger.exception(
            "Automatic allocation failed for task ID %s",
            task.id,
        )

        db.rollback()
        db.refresh(task)

        task.auto_allocation = {
            "success": False,
            "message": (
                "Task was created, but automatic allocation failed. "
                "Check backend logs."
            ),
            "error": str(exc),
            "assignments": [],
            "unallocated_details": [],
        }

        return task

# ============================================================
# TASK UPDATE
# ============================================================

def update_task(db, task_id, task_data, current_user):
    ensure_management_permission(current_user)

    task = get_task_by_id(db, task_id, current_user)

    if task.status in CLOSED_TASK_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Completed or cancelled tasks cannot be edited.",
        )

    values = get_schema_data(task_data)

    protected_fields = {
        "id",
        "created_by",
        "assigned_to",
        "assigned_station_id",
        "status",
        "generation_source",
        "generation_key",
        "generation_status",
        "completed_at",
        "completion_remarks",
    }

    for key in protected_fields:
        values.pop(key, None)

    if "task_title" in values:
        title = str(values["task_title"] or "").strip()

        if len(title) < 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Task title must contain at least 3 characters.",
            )

        values["task_title"] = title

    if "priority" in values:
        values["priority"] = validate_priority(values["priority"])

    if "due_date" in values:
        values["due_date"] = normalize_datetime(values["due_date"])

    duration_fields = {
        "min_duration_days",
        "estimated_duration_days",
        "max_duration_days",
    }

    if duration_fields.intersection(values.keys()):
        durations = validate_task_durations(
            values.get(
                "min_duration_days",
                task.min_duration_days,
            ),
            values.get(
                "estimated_duration_days",
                task.estimated_duration_days,
            ),
            values.get(
                "max_duration_days",
                task.max_duration_days,
            ),
        )

        values.update(durations)

    allowed_fields = {
        "task_title",
        "task_description",
        "priority",
        "due_date",
        "task_category",
        "required_skill",
        "min_duration_days",
        "estimated_duration_days",
        "max_duration_days",
        "priority_score",
    }

    supported_columns = get_task_model_columns()

    for key, value in values.items():
        if key not in allowed_fields or key not in supported_columns:
            continue

        if key == "required_skill" and value is not None:
            value = str(value).strip().upper()

        if key in duration_fields:
            value = decimal_value(value)

        setattr(task, key, value)

    try:
        record_task_audit(
            db,
            "TASK_UPDATED",
            current_user,
            task,
            f"Task updated: {task.task_title}",
        )

        db.commit()
        db.refresh(task)

        return task

    except Exception:
        db.rollback()
        raise


# ============================================================
# TASK STATUS UPDATE
# ============================================================

def update_task_status(
    db,
    task_id,
    new_status,
    completion_remarks=None,
    current_user=None,
):
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )

    new_status = str(new_status or "").upper()

    if new_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid task status.",
        )

    task = get_task_by_id(db, task_id, current_user)

    old_status = task.status

    if old_status == new_status:
        return task

    if new_status not in ALLOWED_STATUS_TRANSITIONS.get(
        old_status, set()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task cannot move from {old_status} to {new_status}.",
        )

    role = get_role(current_user)

    if role == "INVESTIGATOR":
        if task.assigned_to != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can update only your assigned tasks.",
            )

        if new_status == "CANCELLED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Investigators cannot cancel tasks.",
            )

        if new_status == "ASSIGNED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Investigators cannot approve task assignments.",
            )

    elif role in {"STATION_OFFICER", "CHIEF_OFFICER"}:
        ensure_station_scope(
            current_user,
            task.assigned_station_id,
        )

    elif role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to update task status.",
        )

    if new_status == "ASSIGNED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use approve_task_assignment() to assign a task.",
        )

    if new_status == "COMPLETED":
        if not completion_remarks or not completion_remarks.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Completion remarks are required.",
            )

        if not task.assigned_to:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An unassigned task cannot be completed.",
            )

        task.completed_at = get_current_utc_naive()
        task.completion_remarks = completion_remarks.strip()

    else:
        task.completed_at = None
        task.completion_remarks = None

    task.status = new_status

    try:
        record_task_audit(
            db,
            "TASK_STATUS_UPDATED",
            current_user,
            task,
            f"Task status changed from {old_status} to {new_status}.",
        )

        if task.created_by and task.created_by != current_user.id:
            send_task_notification(
                db=db,
                recipient_user_id=task.created_by,
                task=task,
                current_user=current_user,
                notification_type="TASK_STATUS_UPDATED",
                title="Task Status Updated",
                message=(
                    f"Task '{task.task_title}' status changed "
                    f"from {old_status} to {new_status}."
                ),
            )

        db.commit()
        db.refresh(task)

        return task

    except Exception:
        db.rollback()
        raise


# ============================================================
# FIR PRIORITY SCORING
# ============================================================

def calculate_fir_priority_score(fir):
    """
    Transparent rule-based score.

    U = FIR priority
    S = FIR investigation status
    D = incident age / recency
    C = cross-station or linked-case context

    This score is an operational task-prioritization aid.
    It is not a legal severity determination.
    """

    priority_map = {
        "CRITICAL": 100,
        "HIGH": 80,
        "MEDIUM": 55,
        "LOW": 30,
    }

    status_map = {
        "PENDING": 90,
        "REGISTERED": 80,
        "UNDER_INVESTIGATION": 65,
        "SOLVED": 20,
        "CLOSED": 10,
    }

    fir_priority = str(
        getattr(fir, "priority", "MEDIUM")
    ).upper()

    fir_status = str(
        getattr(fir, "status", "REGISTERED")
    ).upper()

    urgency_score = priority_map.get(fir_priority, 55)
    status_score = status_map.get(fir_status, 50)

    incident_date = getattr(fir, "incident_date", None)

    recency_score = 50

    if incident_date:
        try:
            if isinstance(incident_date, datetime):
                incident_date = incident_date.date()

            today = get_current_utc_naive().date()
            age_days = max(
                0,
                (today - incident_date).days,
            )

            if age_days <= 7:
                recency_score = 100
            elif age_days <= 30:
                recency_score = 80
            elif age_days <= 90:
                recency_score = 60
            elif age_days <= 180:
                recency_score = 40
            else:
                recency_score = 20

        except (TypeError, ValueError):
            recency_score = 50

    coordination_score = 50

    score = (
        0.35 * urgency_score
        + 0.25 * status_score
        + 0.25 * recency_score
        + 0.15 * coordination_score
    )

    return round(max(0, min(100, score)), 2)


def score_to_task_priority(score):
    if score >= 80:
        return "URGENT"

    if score >= 60:
        return "HIGH"

    if score >= 40:
        return "MEDIUM"

    return "LOW"


# ============================================================
# AUTOMATIC TASK GENERATION HELPERS
# ============================================================

def get_existing_fir_value(fir, possible_names):
    """
    Safely reads an optional FIR attribute.
    Does not assume that every FIR model has every field.
    """

    for name in possible_names:
        if hasattr(fir, name):
            value = getattr(fir, name)

            if value not in (None, "", [], {}):
                return value

    return None


def make_generation_key(fir_id, category, suffix=""):
    base = f"FIR:{fir_id}:{category}"

    if suffix:
        base = f"{base}:{suffix}"

    return base[:191]


def build_fir_task_suggestions(fir):
    """
    Creates task suggestions only where the FIR record supports them.

    The generated tasks are suggestions, not verified facts.
    """

    suggestions = []

    score = calculate_fir_priority_score(fir)
    priority = score_to_task_priority(score)

    common_duration = DEFAULT_DURATION.copy()

    # 1. Initial case review
    suggestions.append({
        "task_category": "INITIAL_CASE_REVIEW",
        "task_title": "Review initial FIR information",
        "task_description": (
            "Review the available FIR information and identify "
            "the investigation steps requiring officer attention."
        ),
        "required_skill": None,
        **common_duration,
    })

    # 2. Case documentation
    suggestions.append({
        "task_category": "CASE_DOCUMENTATION",
        "task_title": "Review case documentation",
        "task_description": (
            "Review the available case documentation for completeness "
            "and record any missing information."
        ),
        "required_skill": None,
        **common_duration,
    })

    # 3. Suspect information verification
    suspect_value = get_existing_fir_value(
        fir,
        [
            "suspect_name",
            "suspects",
            "accused_name",
            "accused_names",
            "person_details",
        ],
    )

    if suspect_value:
        suggestions.append({
            "task_category": "SUSPECT_VERIFICATION",
            "task_title": "Verify recorded suspect information",
            "task_description": (
                "Verify the suspect-related information recorded in "
                "the FIR. Recorded allegations must not be treated "
                "as established facts."
            ),
            "required_skill": None,
            **common_duration,
        })

    # 4. Vehicle reference verification
    vehicle_value = get_existing_fir_value(
        fir,
        [
            "vehicle_number",
            "vehicle_numbers",
            "vehicle_details",
            "vehicle_registration",
        ],
    )

    if vehicle_value:
        suggestions.append({
            "task_category": "VEHICLE_VERIFICATION",
            "task_title": "Verify recorded vehicle references",
            "task_description": (
                "Verify the vehicle references recorded in the FIR "
                "against available records."
            ),
            "required_skill": None,
            **common_duration,
        })

    # 5. Witness information
    witness_value = get_existing_fir_value(
        fir,
        [
            "witness_name",
            "witness_names",
            "witness_details",
            "witness_information",
        ],
    )

    if witness_value:
        suggestions.append({
            "task_category": "WITNESS_STATEMENT",
            "task_title": "Review witness information",
            "task_description": (
                "Review the witness information available in the FIR "
                "and identify any statement-related follow-up."
            ),
            "required_skill": None,
            **common_duration,
        })

    # 6. CCTV review only when a CCTV reference exists
    cctv_value = get_existing_fir_value(
        fir,
        [
            "cctv_reference",
            "cctv_details",
            "cctv_location",
            "cctv_available",
            "cctv_status",
        ],
    )

    if cctv_value:
        cctv_status = str(
            get_existing_fir_value(
                fir,
                ["cctv_status", "cctv_review_status"],
            ) or ""
        ).upper()

        if cctv_status not in {
            "REVIEWED",
            "COMPLETED",
            "NOT_REQUIRED",
        }:
            suggestions.append({
                "task_category": "CCTV_REVIEW",
                "task_title": "Review available CCTV reference",
                "task_description": (
                    "Review the CCTV reference recorded in the FIR "
                    "and update the review status."
                ),
                "required_skill": None,
                **common_duration,
            })

    # 7. Location verification
    location_value = get_existing_fir_value(
        fir,
        [
            "incident_location",
            "location",
            "incident_address",
        ],
    )

    if location_value:
        suggestions.append({
            "task_category": "LOCATION_VERIFICATION",
            "task_title": "Verify incident location details",
            "task_description": (
                "Verify the incident location details recorded in "
                "the FIR."
            ),
            "required_skill": None,
            **common_duration,
        })

    return suggestions, score, priority


# ============================================================
# AUTOMATIC TASK GENERATION
# ============================================================

def generate_tasks_for_fir(db, fir_id, current_user):
    """
    Generate idempotent task suggestions for one FIR.

    Only management roles can generate suggestions.
    Generated tasks remain CREATED and PENDING_REVIEW.
    They are never automatically assigned.
    """

    ensure_management_permission(current_user)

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

    ensure_station_scope(current_user, fir.station_id)

    if str(getattr(fir, "status", "")).upper() in {
        "SOLVED",
        "CLOSED",
    }:
        return {
            "fir_id": fir.id,
            "created_count": 0,
            "skipped_count": 0,
            "tasks": [],
            "message": "No automatic tasks generated for a closed FIR.",
        }

    suggestions, score, priority = build_fir_task_suggestions(fir)

    created_tasks = []
    skipped_count = 0

    try:
        for suggestion in suggestions:
            category = suggestion["task_category"]

            generation_key = make_generation_key(
                fir.id,
                category,
            )

            existing = (
                db.query(Task)
                .filter(Task.generation_key == generation_key)
                .first()
            )

            if existing:
                skipped_count += 1
                continue

            task_values = {
                "task_title": suggestion["task_title"],
                "task_description": suggestion[
                    "task_description"
                ],
                "related_fir_id": fir.id,
                "related_case_link_id": None,
                "assigned_station_id": fir.station_id,
                "assigned_to": None,
                "created_by": current_user.id,
                "priority": priority,
                "status": "CREATED",
                "due_date": None,
            }

            task_values.update(
                get_optional_task_values({
                    "task_category": category,
                    "generation_source": "AUTO",
                    "generation_key": generation_key,
                    "generation_status": "PENDING_REVIEW",
                    "required_skill": suggestion.get(
                        "required_skill"
                    ),
                    "min_duration_days": suggestion[
                        "min_duration_days"
                    ],
                    "estimated_duration_days": suggestion[
                        "estimated_duration_days"
                    ],
                    "max_duration_days": suggestion[
                        "max_duration_days"
                    ],
                    "priority_score": Decimal(str(score)),
                })
            )

            task = Task(**task_values)

            db.add(task)

            try:
                db.flush()
            except IntegrityError:
                # Another request may have generated the same task.
                db.rollback()
                skipped_count += 1
                continue

            created_tasks.append(task)

            record_task_audit(
                db,
                "AUTO_TASK_GENERATED",
                current_user,
                task,
                (
                    f"Automatic task suggestion generated for "
                    f"FIR {fir.fir_number}: {task.task_title}"
                ),
            )

        db.commit()

        for task in created_tasks:
            db.refresh(task)

        return {
            "fir_id": fir.id,
            "created_count": len(created_tasks),
            "skipped_count": skipped_count,
            "priority_score": score,
            "priority": priority,
            "tasks": created_tasks,
        }

    except Exception:
        db.rollback()
        raise


def generate_tasks_for_accessible_firs(db, current_user):
    """
    Generate task suggestions for FIRs visible to the current
    management user.
    """

    ensure_management_permission(current_user)

    query = db.query(FIR)

    if get_role(current_user) != "ADMIN":
        ensure_station_assigned(current_user)

        query = query.filter(
            FIR.station_id == current_user.station_id
        )

    firs = (
        query
        .filter(
            ~FIR.status.in_(["SOLVED", "CLOSED"])
        )
        .order_by(FIR.id.asc())
        .all()
    )

    results = []

    for fir in firs:
        result = generate_tasks_for_fir(
            db,
            fir.id,
            current_user,
        )

        results.append(result)

    return {
        "fir_count": len(firs),
        "created_count": sum(
            item["created_count"] for item in results
        ),
        "skipped_count": sum(
            item["skipped_count"] for item in results
        ),
        "results": results,
    }


# ============================================================
# GENERATED TASK REVIEW
# ============================================================

def review_generated_task(
    db,
    task_id,
    decision,
    current_user,
):
    """
    Approve or reject an automatically generated suggestion.

    Approval makes the task eligible for allocation.
    It does not assign the task.
    """

    ensure_management_permission(current_user)

    task = get_task_by_id(db, task_id, current_user)

    if task.generation_source != "AUTO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only automatically generated tasks can be reviewed here.",
        )

    if task.generation_status != "PENDING_REVIEW":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This generated task has already been reviewed.",
        )

    decision = str(decision or "").upper()

    if decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision must be APPROVED or REJECTED.",
        )

    if decision == "REJECTED":
        task.generation_status = "REJECTED"
        task.status = "CANCELLED"
    else:
        task.generation_status = "APPROVED"

    try:
        record_task_audit(
            db,
            "AUTO_TASK_REVIEWED",
            current_user,
            task,
            f"Generated task review decision: {decision}.",
        )

        db.commit()
        db.refresh(task)

        return task

    except Exception:
        db.rollback()
        raise


# ============================================================
# INVESTIGATOR WORKLOAD
# ============================================================

def get_investigator_workload(db, investigator_id):
    return (
        db.query(func.count(Task.id))
        .filter(
            Task.assigned_to == investigator_id,
            Task.status.in_(list(ACTIVE_TASK_STATUSES)),
        )
        .scalar()
        or 0
    )


def get_eligible_investigators(db, station_id):
    investigators = (
        db.query(User)
        .filter(
            User.station_id == station_id,
            User.is_active.is_(True),
        )
        .all()
    )

    return [
        investigator
        for investigator in investigators
        if get_role(investigator) == "INVESTIGATOR"
    ]


# ============================================================
# ALLOCATION RECOMMENDATIONS
# ============================================================

def get_task_allocation_recommendations(
    db,
    current_user,
    task_ids=None,
):
    """
    Workload-balanced recommendation only.

    This function does not update Task.assigned_to or Task.status.
    """

    ensure_management_permission(current_user)

    query = get_accessible_task_query(db, current_user)

    query = query.filter(
        Task.assigned_to.is_(None),
        Task.status == "CREATED",
    )

    if "generation_status" in get_task_model_columns():
        query = query.filter(
            or_(
                Task.generation_source == "MANUAL",
                Task.generation_status == "APPROVED",
                Task.generation_status.is_(None),
            )
        )

    if task_ids:
        query = query.filter(Task.id.in_(task_ids))

    tasks = (
        query
        .order_by(
            Task.priority_score.desc(),
            Task.created_at.asc(),
        )
        .all()
    )

    workload_cache = {}
    recommendations = []

    for task in tasks:
        investigators = get_eligible_investigators(
            db,
            task.assigned_station_id,
        )

        if not investigators:
            recommendations.append({
                "task_id": task.id,
                "task_title": task.task_title,
                "assigned_station_id": task.assigned_station_id,
                "recommended_investigator_id": None,
                "recommended_investigator_name": None,
                "current_workload": None,
                "reason": (
                    "No active investigator is available at the "
                    "task's assigned station."
                ),
            })
            continue

        candidates = []

        for investigator in investigators:
            if investigator.id not in workload_cache:
                workload_cache[investigator.id] = (
                    get_investigator_workload(
                        db,
                        investigator.id,
                    )
                )

            workload = workload_cache[investigator.id]

            candidates.append((
                workload,
                investigator.full_name or "",
                investigator.id,
                investigator,
            ))

        candidates.sort(
            key=lambda item: (
                item[0],
                item[1].lower(),
                item[2],
            )
        )

        selected_workload, _, _, selected = candidates[0]

        recommendations.append({
            "task_id": task.id,
            "task_title": task.task_title,
            "assigned_station_id": task.assigned_station_id,
            "recommended_investigator_id": selected.id,
            "recommended_investigator_name": selected.full_name,
            "current_workload": selected_workload,
            "reason": (
                "Recommended because this eligible investigator "
                "has the lowest current active-task workload "
                "among investigators at the same station."
            ),
        })

        # Balance the remaining recommendations in this result.
        workload_cache[selected.id] = selected_workload + 1

    return {
        "total_tasks": len(tasks),
        "recommendations": recommendations,
        "assignment_performed": False,
    }


# ============================================================
# APPROVED TASK ASSIGNMENT
# ============================================================

def approve_task_assignment(
    db,
    task_id,
    investigator_id,
    current_user,
    allow_reassignment=False,
):
    """
    This is the only function in this service that performs
    the actual assignment.

    Must be called after an authorized officer approves the
    recommendation.
    """

    ensure_management_permission(current_user)

    task = get_task_by_id(db, task_id, current_user)

    if task.status in CLOSED_TASK_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Closed tasks cannot be assigned.",
        )

    if task.assigned_to and not allow_reassignment:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Task is already assigned. Explicit reassignment approval is required.",
        )

    if task.status not in {"CREATED", "ASSIGNED", "ON_HOLD"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only unstarted tasks can be assigned or reassigned.",
        )

    validate_assignment(
        db,
        task.assigned_station_id,
        investigator_id,
    )

    investigator = (
        db.query(User)
        .filter(User.id == investigator_id)
        .first()
    )

    old_assignee = task.assigned_to

    task.assigned_to = investigator_id
    task.status = "ASSIGNED"

    try:
        record_task_audit(
            db,
            "TASK_ASSIGNED" if not old_assignee else "TASK_REASSIGNED",
            current_user,
            task,
            (
                f"Task assigned to investigator "
                f"{investigator.full_name}."
            ),
        )

        notify_assigned_investigator(
            db,
            task,
            current_user,
        )

        db.commit()
        db.refresh(task)

        return {
            "task": task,
            "previous_assignee_id": old_assignee,
            "assigned_investigator_id": investigator_id,
            "approved_by": current_user.id,
            "assignment_performed": True,
        }

    except Exception:
        db.rollback()
        raise


# ============================================================
# MONTE CARLO INPUT PREPARATION
# ============================================================

def get_monte_carlo_task_inputs(
    db,
    current_user,
    task_ids=None,
):
    """
    Supplies real task duration ranges to the Monte Carlo engine.

    Availability probabilities are intentionally not invented here.
    The simulation engine must receive availability assumptions
    from explicit configuration or validated historical data.
    """

    query = get_accessible_task_query(db, current_user)

    query = query.filter(
        Task.status.in_(list(ACTIVE_TASK_STATUSES))
    )

    if task_ids:
        query = query.filter(Task.id.in_(task_ids))

    tasks = query.order_by(Task.id.asc()).all()

    result = []

    for task in tasks:
        minimum = decimal_value(task.min_duration_days)
        estimate = decimal_value(task.estimated_duration_days)
        maximum = decimal_value(task.max_duration_days)

        # Use an explicitly labelled fallback only when no
        # duration values were saved for the task.
        if minimum is None and estimate is None and maximum is None:
            minimum = DEFAULT_DURATION["min_duration_days"]
            estimate = DEFAULT_DURATION["estimated_duration_days"]
            maximum = DEFAULT_DURATION["max_duration_days"]

            duration_source = "DEFAULT_ESTIMATE"
        else:
            duration_source = "TASK_DURATION_FIELDS"

            minimum = minimum or estimate or maximum
            estimate = estimate or minimum or maximum
            maximum = maximum or estimate or minimum

        result.append({
            "task_id": task.id,
            "task_title": task.task_title,
            "assigned_station_id": task.assigned_station_id,
            "assigned_to": task.assigned_to,
            "priority": task.priority,
            "status": task.status,
            "min_duration_days": float(minimum),
            "estimated_duration_days": float(estimate),
            "max_duration_days": float(maximum),
            "duration_source": duration_source,
        })

    return {
        "tasks": result,
        "task_count": len(result),
        "availability_probabilities_included": False,
        "note": (
            "Provide investigator availability probabilities "
            "separately from explicit configuration or validated "
            "historical data. They are not inferred by this service."
        ),
    }
