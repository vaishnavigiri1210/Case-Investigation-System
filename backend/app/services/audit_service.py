
from typing import Optional

from fastapi import Request
from sqlalchemy.orm import Session

from backend.app.models.audit_log import AuditLog


def create_audit_log(
    db: Session,
    action: str,
    user_id: Optional[int] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
    description: Optional[str] = None,
    request: Optional[Request] = None,
):
    """
    Add one audit record to the current database transaction.

    This function does not commit. The calling route controls
    the transaction so audit records remain consistent.
    """

    ip_address = None
    user_agent = None

    if request is not None:
        if request.client:
            ip_address = request.client.host

        user_agent = request.headers.get("user-agent")

        if user_agent and len(user_agent) > 500:
            user_agent = user_agent[:500]

    log = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    db.add(log)

    return log
