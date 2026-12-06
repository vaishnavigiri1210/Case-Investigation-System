
from typing import Optional, Iterable

from sqlalchemy.orm import Session

from backend.app.models.notification import Notification
from backend.app.models.user import User


def create_notification(
    db: Session,
    recipient_user_id: int,
    notification_type: str,
    title: str,
    message: str,
    station_id: Optional[int] = None,
    created_by: Optional[int] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[int] = None,
    priority: str = "NORMAL",
):
    """
    Create a notification for one user.
    Does not commit the transaction.
    """

    notification = Notification(
        recipient_user_id=recipient_user_id,
        station_id=station_id,
        created_by=created_by,
        notification_type=notification_type,
        title=title,
        message=message,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        priority=priority,
    )

    db.add(notification)

    return notification


def notify_station_users(
    db: Session,
    station_id: int,
    notification_type: str,
    title: str,
    message: str,
    created_by: Optional[int] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[int] = None,
    priority: str = "NORMAL",
    exclude_user_id: Optional[int] = None,
    roles: Optional[Iterable[str]] = None,
):
    """
    Notify active users belonging to a station.

    Optionally restrict recipients to selected roles.
    """

    query = db.query(User).filter(
        User.station_id == station_id,
        User.is_active.is_(True),
    )

    if exclude_user_id is not None:
        query = query.filter(User.id != exclude_user_id)

    if roles:
        query = query.filter(User.role.in_(list(roles)))

    recipients = query.all()

    created = []

    for user in recipients:
        created.append(
            create_notification(
                db=db,
                recipient_user_id=user.id,
                station_id=station_id,
                created_by=created_by,
                notification_type=notification_type,
                title=title,
                message=message,
                related_entity_type=related_entity_type,
                related_entity_id=related_entity_id,
                priority=priority,
            )
        )

    return created
