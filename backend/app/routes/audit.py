
from datetime import datetime, date, time
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from backend.app.database import get_db
from backend.app.models.audit_log import AuditLog
from backend.app.models.user import User
from backend.app.security.authentication import get_current_user


router = APIRouter(
    prefix="/api/audit",
    tags=["Audit Monitoring"],
)


def apply_audit_scope(query, current_user: User):
    """
    ADMIN: global access.
    STATION_OFFICER: users belonging to own station.
    INVESTIGATOR: own audit records only.
    """

    if current_user.role == "ADMIN":
        return query

    if current_user.role == "STATION_OFFICER":
        if current_user.station_id is None:
            return query.filter(AuditLog.user_id == current_user.id)

        return query.join(
            User,
            AuditLog.user_id == User.id,
        ).filter(
            User.station_id == current_user.station_id
        )

    return query.filter(
        AuditLog.user_id == current_user.id
    )


def serialize_audit(log: AuditLog):
    user = log.user

    return {
        "id": log.id,
        "user_id": log.user_id,
        "user_name": user.full_name if user else "System / Unknown",
        "user_role": user.role if user else None,
        "station_id": user.station_id if user else None,
        "action": log.action,
        "entity_type": log.entity_type,
        "entity_id": log.entity_id,
        "description": log.description,
        "ip_address": log.ip_address,
        "user_agent": log.user_agent,
        "created_at": (
            log.created_at.isoformat()
            if log.created_at else None
        ),
    }


@router.get("/logs")
def get_audit_logs(
    action: Optional[str] = Query(default=None),
    entity_type: Optional[str] = Query(default=None),
    user_id: Optional[int] = Query(default=None, gt=0),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(AuditLog).options(
        joinedload(AuditLog.user)
    )

    query = apply_audit_scope(query, current_user)

    if action:
        query = query.filter(
            AuditLog.action.ilike(f"%{action.strip()}%")
        )

    if entity_type:
        query = query.filter(
            AuditLog.entity_type.ilike(
                f"%{entity_type.strip()}%"
            )
        )

    if user_id is not None:
        query = query.filter(
            AuditLog.user_id == user_id
        )

    if date_from:
        query = query.filter(
            AuditLog.created_at >= datetime.combine(
                date_from,
                time.min,
            )
        )

    if date_to:
        query = query.filter(
            AuditLog.created_at <= datetime.combine(
                date_to,
                time.max,
            )
        )

    total = query.count()

    logs = (
        query
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [serialize_audit(log) for log in logs],
    }


@router.get("/summary")
def get_audit_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    base_query = db.query(AuditLog)
    base_query = apply_audit_scope(
        base_query,
        current_user,
    )

    total = base_query.count()

    today_start = datetime.combine(
        date.today(),
        time.min,
    )

    today_count = base_query.filter(
        AuditLog.created_at >= today_start
    ).count()

    failed_logins = base_query.filter(
        AuditLog.action.in_([
            "LOGIN_FAILED",
            "LOGIN_LOCKED",
        ])
    ).count()

    successful_logins = base_query.filter(
        AuditLog.action == "LOGIN_SUCCESS"
    ).count()

    recent = (
        base_query
        .options(joinedload(AuditLog.user))
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )

    return {
        "total_events": total,
        "today_events": today_count,
        "failed_login_events": failed_logins,
        "successful_login_events": successful_logins,
        "recent_activity": [
            serialize_audit(item)
            for item in recent
        ],
    }
