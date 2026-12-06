
from pathlib import Path
from uuid import uuid4
import mimetypes

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile
)
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user


router = APIRouter(
    prefix="/api/notifications",
    tags=["Notification Center"]
)


# =========================================================
# CONFIGURATION
# =========================================================

UPLOAD_DIR = (
    Path(__file__).resolve().parents[3]
    / "uploads"
    / "notifications"
)

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".doc",
    ".docx",
    ".txt",
    ".xlsx"
}

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_ATTACHMENTS = 5

ALLOWED_ROLES = {
    "ADMIN",
    "STATION_OFFICER",
    "CHIEF_OFFICER",
    "INVESTIGATOR",
    "INVESTIGATION_OFFICER"
}

VALID_PRIORITIES = {
    "LOW",
    "NORMAL",
    "HIGH",
    "URGENT"
}

VALID_RECIPIENT_TYPES = {
    "USER",
    "ALL_USERS",
    "ALL_STATIONS",
    "STATION",
    "ROLE"
}


# =========================================================
# USER HELPERS
# =========================================================

def current_user_id(user):
    return int(user.id)


def current_role(user):
    role = getattr(user, "role", "")
    return str(getattr(role, "value", role)).upper()


def current_station_id(user):
    value = getattr(user, "station_id", None)
    return int(value) if value is not None else None


def ensure_allowed_user(user):
    if current_role(user) not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to use Notification Center."
        )


# =========================================================
# FILE HELPERS
# =========================================================

async def save_upload_files(attachments):
    """
    Validate and save uploaded files.
    Returns:
        saved_files: physical paths for rollback cleanup
        file_records: metadata for database insertion
    """

    if len(attachments) > MAX_ATTACHMENTS:
        raise HTTPException(
            status_code=400,
            detail="Maximum 5 attachments are allowed."
        )

    saved_files = []
    file_records = []

    try:
        for upload in attachments:

            original_name = Path(
                upload.filename or "attachment"
            ).name

            extension = Path(
                original_name
            ).suffix.lower()

            if extension not in ALLOWED_EXTENSIONS:
                raise HTTPException(
                    status_code=400,
                    detail=f"File type not allowed: {original_name}"
                )

            content = await upload.read()

            if not content:
                raise HTTPException(
                    status_code=400,
                    detail=f"Empty file is not allowed: {original_name}"
                )

            if len(content) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"File must be under 10 MB: {original_name}"
                )

            stored_name = f"{uuid4().hex}{extension}"
            destination = UPLOAD_DIR / stored_name

            destination.write_bytes(content)
            saved_files.append(destination)

            file_records.append({
                "original_filename": original_name,
                "stored_filename": stored_name,
                "file_path": str(destination),
                "mime_type": (
                    upload.content_type
                    or mimetypes.guess_type(original_name)[0]
                ),
                "file_size": len(content)
            })

        return saved_files, file_records

    except Exception:
        for path in saved_files:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass
        raise


def cleanup_saved_files(saved_files):
    for path in saved_files:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass


def insert_attachment_records(
    db,
    notification_id,
    uploaded_by,
    file_records,
    reply_id=None
):
    for file_record in file_records:
        db.execute(
            text("""
                INSERT INTO notification_attachments
                (
                    notification_id,
                    reply_id,
                    original_filename,
                    stored_filename,
                    file_path,
                    mime_type,
                    file_size,
                    uploaded_by
                )
                VALUES
                (
                    :notification_id,
                    :reply_id,
                    :original_filename,
                    :stored_filename,
                    :file_path,
                    :mime_type,
                    :file_size,
                    :uploaded_by
                )
            """),
            {
                **file_record,
                "notification_id": notification_id,
                "reply_id": reply_id,
                "uploaded_by": uploaded_by
            }
        )


def get_root_attachments(db, notification_id):
    rows = db.execute(
        text("""
            SELECT
                id,
                original_filename,
                mime_type,
                file_size
            FROM notification_attachments
            WHERE notification_id = :notification_id
              AND reply_id IS NULL
            ORDER BY id
        """),
        {
            "notification_id": notification_id
        }
    ).mappings().all()

    return [dict(row) for row in rows]


def get_reply_attachments(db, reply_id):
    rows = db.execute(
        text("""
            SELECT
                id,
                original_filename,
                mime_type,
                file_size
            FROM notification_attachments
            WHERE reply_id = :reply_id
            ORDER BY id
        """),
        {
            "reply_id": reply_id
        }
    ).mappings().all()

    return [dict(row) for row in rows]


# =========================================================
# NOTIFICATION ACCESS
# =========================================================

def get_notification_access(db, notification_id, user_id):

    row = db.execute(
        text("""
            SELECT
                id,
                recipient_user_id,
                created_by,
                title,
                message,
                priority,
                is_read,
                read_at,
                created_at,
                deleted_by_sender_at,
                deleted_by_recipient_at
            FROM notifications
            WHERE id = :notification_id
              AND (
                    recipient_user_id = :user_id
                    OR created_by = :user_id
              )
        """),
        {
            "notification_id": notification_id,
            "user_id": user_id
        }
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Notification not found."
        )

    return row


# =========================================================
# RECIPIENT RESOLUTION
# =========================================================

def resolve_recipients(
    db,
    sender,
    recipient_type,
    station_id=None,
    recipient_user_id=None,
    role_target=None
):

    sender_id = current_user_id(sender)
    recipient_type = recipient_type.upper()

    if recipient_type == "USER":

        if not recipient_user_id:
            raise HTTPException(
                status_code=400,
                detail="Select a recipient."
            )

        rows = db.execute(
            text("""
                SELECT id
                FROM users
                WHERE id = :user_id
                  AND is_active = 1
            """),
            {
                "user_id": recipient_user_id
            }
        ).mappings().all()

    elif recipient_type == "ALL_USERS":

        rows = db.execute(
            text("""
                SELECT id
                FROM users
                WHERE is_active = 1
            """)
        ).mappings().all()

    elif recipient_type == "ALL_STATIONS":

        rows = db.execute(
            text("""
                SELECT u.id
                FROM users u
                INNER JOIN stations s
                    ON s.id = u.station_id
                WHERE u.is_active = 1
                  AND s.is_active = 1
            """)
        ).mappings().all()

    elif recipient_type == "STATION":

        if not station_id:
            raise HTTPException(
                status_code=400,
                detail="Select a station."
            )

        rows = db.execute(
            text("""
                SELECT u.id
                FROM users u
                INNER JOIN stations s
                    ON s.id = u.station_id
                WHERE u.station_id = :station_id
                  AND u.is_active = 1
                  AND s.is_active = 1
            """),
            {
                "station_id": station_id
            }
        ).mappings().all()

    elif recipient_type == "ROLE":

        valid_roles = {
            "ADMIN",
            "STATION_OFFICER",
            "CHIEF_OFFICER",
            "INVESTIGATOR",
            "INVESTIGATION_OFFICER"
        }

        role_target = (
            str(role_target).upper()
            if role_target
            else ""
        )

        if role_target not in valid_roles:
            raise HTTPException(
                status_code=400,
                detail="Select a valid role."
            )

        rows = db.execute(
            text("""
                SELECT id
                FROM users
                WHERE role = :role
                  AND is_active = 1
            """),
            {
                "role": role_target
            }
        ).mappings().all()

    else:
        raise HTTPException(
            status_code=400,
            detail="Invalid recipient type."
        )

    recipient_ids = sorted({
        int(row["id"])
        for row in rows
        if int(row["id"]) != sender_id
    })

    if not recipient_ids:
        raise HTTPException(
            status_code=400,
            detail="No eligible recipients found."
        )

    return recipient_ids


# =========================================================
# RECIPIENT OPTIONS
# =========================================================

@router.get("/recipient-options")
def recipient_options(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):

    ensure_allowed_user(current_user)

    stations = db.execute(
        text("""
            SELECT
                id,
                station_name,
                station_code
            FROM stations
            WHERE is_active = 1
            ORDER BY station_name
        """)
    ).mappings().all()

    users = db.execute(
        text("""
            SELECT
                u.id,
                u.full_name,
                u.role,
                u.station_id,
                s.station_name
            FROM users u
            LEFT JOIN stations s
                ON s.id = u.station_id
            WHERE u.is_active = 1
              AND u.id != :current_user_id
            ORDER BY u.full_name
        """),
        {
            "current_user_id": current_user_id(current_user)
        }
    ).mappings().all()

    return {
        "recipient_types": [
            "USER",
            "ALL_USERS",
            "ALL_STATIONS",
            "STATION",
            "ROLE"
        ],
        "roles": sorted(ALLOWED_ROLES),
        "stations": [
            dict(row) for row in stations
        ],
        "users": [
            dict(row) for row in users
        ]
    }


# =========================================================
# SEND NOTIFICATION
# =========================================================

@router.post("/send")
async def send_notification(

    recipient_type: str = Form(...),
    title: str = Form(...),
    message: str = Form(...),

    priority: str = Form("NORMAL"),

    station_id: int | None = Form(None),
    recipient_user_id: int | None = Form(None),
    role_target: str | None = Form(None),

    attachments: list[UploadFile] = File(default=[]),

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    title = title.strip()
    message = message.strip()

    priority = priority.upper()
    recipient_type = recipient_type.upper()

    if not title or len(title) > 180:
        raise HTTPException(
            status_code=400,
            detail="Title is required and must be under 180 characters."
        )

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message is required."
        )

    if priority not in VALID_PRIORITIES:
        raise HTTPException(
            status_code=400,
            detail="Invalid priority."
        )

    if recipient_type not in VALID_RECIPIENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Invalid recipient type."
        )

    recipient_ids = resolve_recipients(
        db=db,
        sender=current_user,
        recipient_type=recipient_type,
        station_id=station_id,
        recipient_user_id=recipient_user_id,
        role_target=role_target
    )

    saved_files = []

    try:

        saved_files, file_records = await save_upload_files(
            attachments
        )

        sender_id = current_user_id(current_user)
        sender_station = current_station_id(current_user)

        for recipient_id in recipient_ids:

            result = db.execute(
                text("""
                    INSERT INTO notifications
                    (
                        recipient_user_id,
                        station_id,
                        created_by,
                        notification_type,
                        title,
                        message,
                        priority,
                        is_read,
                        created_at
                    )
                    VALUES
                    (
                        :recipient_id,
                        :station_id,
                        :sender_id,
                        'DIRECT_MESSAGE',
                        :title,
                        :message,
                        :priority,
                        0,
                        CURRENT_TIMESTAMP
                    )
                """),
                {
                    "recipient_id": recipient_id,
                    "station_id": sender_station,
                    "sender_id": sender_id,
                    "title": title,
                    "message": message,
                    "priority": priority
                }
            )

            notification_id = result.lastrowid

            insert_attachment_records(
                db=db,
                notification_id=notification_id,
                uploaded_by=sender_id,
                file_records=file_records
            )

        db.commit()

        return {
            "message": "Notification sent successfully.",
            "recipient_count": len(recipient_ids)
        }

    except Exception:
        db.rollback()
        cleanup_saved_files(saved_files)
        raise


# =========================================================
# LIST NOTIFICATIONS
# =========================================================

@router.get("")
def list_notifications(

    box: str = "ALL",
    status: str = "ALL",
    priority: str | None = None,

    limit: int = 50,
    offset: int = 0,

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    user_id = current_user_id(current_user)

    box = box.upper()
    status = status.upper()

    if box not in {
        "ALL",
        "RECEIVED",
        "SENT",
        "TRASH"
    }:
        raise HTTPException(
            status_code=400,
            detail="Invalid notification box."
        )

    if status not in {
        "ALL",
        "READ",
        "UNREAD"
    }:
        raise HTTPException(
            status_code=400,
            detail="Invalid notification status."
        )

    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 200."
        )

    if offset < 0:
        raise HTTPException(
            status_code=400,
            detail="Offset cannot be negative."
        )

    conditions = []

    params = {
        "user_id": user_id,
        "limit": limit,
        "offset": offset
    }

    # -----------------------------------------------------
    # BOX FILTER + USER-SIDE SOFT DELETE
    # -----------------------------------------------------

    if box == "RECEIVED":

        conditions.append("""
            n.recipient_user_id = :user_id
            AND n.deleted_by_recipient_at IS NULL
        """)

    elif box == "SENT":

        conditions.append("""
            n.created_by = :user_id
            AND n.deleted_by_sender_at IS NULL
        """)

    elif box == "TRASH":

        conditions.append("""
            (
                (
                    n.created_by = :user_id
                    AND n.deleted_by_sender_at IS NOT NULL
                )
                OR
                (
                    n.recipient_user_id = :user_id
                    AND n.deleted_by_recipient_at IS NOT NULL
                )
            )
        """)

    else:

        conditions.append("""
            (
                (
                    n.recipient_user_id = :user_id
                    AND n.deleted_by_recipient_at IS NULL
                )
                OR
                (
                    n.created_by = :user_id
                    AND n.deleted_by_sender_at IS NULL
                )
            )
        """)

    # -----------------------------------------------------
    # READ STATUS FILTER
    # -----------------------------------------------------

    if status == "READ":

        conditions.append("""
            (
                (
                    n.recipient_user_id = :user_id
                    AND n.is_read = 1
                )
                OR n.created_by = :user_id
            )
        """)

    elif status == "UNREAD":

        conditions.append("""
            n.recipient_user_id = :user_id
            AND n.is_read = 0
        """)

    # -----------------------------------------------------
    # PRIORITY FILTER
    # -----------------------------------------------------

    if priority:

        priority = priority.upper()

        if priority not in VALID_PRIORITIES:
            raise HTTPException(
                status_code=400,
                detail="Invalid priority."
            )

        conditions.append(
            "n.priority = :priority"
        )

        params["priority"] = priority

    where_sql = " AND ".join(conditions)

    # -----------------------------------------------------
    # TOTAL COUNT
    # -----------------------------------------------------

    total = db.execute(
        text(f"""
            SELECT COUNT(*)
            FROM notifications n
            WHERE {where_sql}
        """),
        params
    ).scalar() or 0

    # -----------------------------------------------------
    # FETCH NOTIFICATIONS
    # -----------------------------------------------------

    rows = db.execute(
        text(f"""
            SELECT

                n.id,
                n.recipient_user_id,
                n.created_by,
                n.title,
                n.message,
                n.priority,
                n.is_read,
                n.read_at,
                n.created_at,

                n.deleted_by_sender_at,
                n.deleted_by_recipient_at,

                sender.full_name AS sender_name,
                sender.role AS sender_role,
                sender_station.station_name AS sender_station,

                recipient.full_name AS recipient_name,
                recipient.role AS recipient_role,
                recipient_station.station_name AS recipient_station,

                CASE
                    WHEN n.created_by = :user_id
                    THEN 'SENT'
                    ELSE 'RECEIVED'
                END AS direction,

                (
                    SELECT COUNT(*)
                    FROM notification_replies r
                    WHERE r.notification_id = n.id
                ) AS reply_count,

                (
                    SELECT COUNT(*)
                    FROM notification_replies r

                    LEFT JOIN notification_reply_reads rr
                        ON rr.reply_id = r.id
                        AND rr.user_id = :user_id

                    WHERE r.notification_id = n.id
                      AND r.sender_user_id != :user_id
                      AND rr.id IS NULL
                ) AS unread_reply_count

            FROM notifications n

            LEFT JOIN users sender
                ON sender.id = n.created_by

            LEFT JOIN stations sender_station
                ON sender_station.id = sender.station_id

            LEFT JOIN users recipient
                ON recipient.id = n.recipient_user_id

            LEFT JOIN stations recipient_station
                ON recipient_station.id = recipient.station_id

            WHERE {where_sql}

            ORDER BY n.created_at DESC, n.id DESC

            LIMIT :limit
            OFFSET :offset

        """),
        params
    ).mappings().all()

    items = []

    for row in rows:

        item = dict(row)

        item["attachments"] = get_root_attachments(
            db,
            item["id"]
        )

        items.append(item)

    return {
        "items": items,
        "total": int(total)
    }


# =========================================================
# UNREAD COUNT
# =========================================================

@router.get("/unread-count")
def unread_count(

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    user_id = current_user_id(current_user)

    count = db.execute(
        text("""
            SELECT COUNT(*)
            FROM notifications
            WHERE recipient_user_id = :user_id
              AND is_read = 0
              AND deleted_by_recipient_at IS NULL
        """),
        {
            "user_id": user_id
        }
    ).scalar() or 0

    return {
        "unread_count": int(count)
    }


# =========================================================
# MARK SINGLE NOTIFICATION AS READ
# =========================================================

@router.patch("/{notification_id}/read")
def mark_notification_read(

    notification_id: int,

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    result = db.execute(
        text("""
            UPDATE notifications

            SET
                is_read = 1,
                read_at = CURRENT_TIMESTAMP

            WHERE id = :notification_id
              AND recipient_user_id = :user_id
              AND deleted_by_recipient_at IS NULL
        """),
        {
            "notification_id": notification_id,
            "user_id": current_user_id(current_user)
        }
    )

    if result.rowcount == 0:
        raise HTTPException(
            status_code=404,
            detail="Received notification not found."
        )

    db.commit()

    return {
        "message": "Marked as read."
    }


# =========================================================
# MARK ALL NOTIFICATIONS AS READ
# =========================================================

@router.patch("/read-all")
def mark_all_read(

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    db.execute(
        text("""
            UPDATE notifications

            SET
                is_read = 1,
                read_at = CURRENT_TIMESTAMP

            WHERE recipient_user_id = :user_id
              AND is_read = 0
              AND deleted_by_recipient_at IS NULL
        """),
        {
            "user_id": current_user_id(current_user)
        }
    )

    db.commit()

    return {
        "message": "All received notifications marked as read."
    }


# =========================================================
# DELETE NOTIFICATION - SOFT DELETE
# =========================================================

@router.delete("/{notification_id}")
def delete_notification(

    notification_id: int,

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    user_id = current_user_id(current_user)

    notification = get_notification_access(
        db,
        notification_id,
        user_id
    )

    if int(notification["created_by"]) == user_id:

        db.execute(
            text("""
                UPDATE notifications
                SET deleted_by_sender_at = CURRENT_TIMESTAMP
                WHERE id = :notification_id
                  AND created_by = :user_id
                  AND deleted_by_sender_at IS NULL
            """),
            {
                "notification_id": notification_id,
                "user_id": user_id
            }
        )

    elif int(notification["recipient_user_id"]) == user_id:

        db.execute(
            text("""
                UPDATE notifications
                SET deleted_by_recipient_at = CURRENT_TIMESTAMP
                WHERE id = :notification_id
                  AND recipient_user_id = :user_id
                  AND deleted_by_recipient_at IS NULL
            """),
            {
                "notification_id": notification_id,
                "user_id": user_id
            }
        )

    db.commit()

    return {
        "message": "Notification moved to Deleted."
    }


# =========================================================
# RESTORE NOTIFICATION
# =========================================================

@router.patch("/{notification_id}/restore")
def restore_notification(

    notification_id: int,

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    user_id = current_user_id(current_user)

    notification = get_notification_access(
        db,
        notification_id,
        user_id
    )

    if int(notification["created_by"]) == user_id:

        result = db.execute(
            text("""
                UPDATE notifications
                SET deleted_by_sender_at = NULL
                WHERE id = :notification_id
                  AND created_by = :user_id
                  AND deleted_by_sender_at IS NOT NULL
            """),
            {
                "notification_id": notification_id,
                "user_id": user_id
            }
        )

    elif int(notification["recipient_user_id"]) == user_id:

        result = db.execute(
            text("""
                UPDATE notifications
                SET deleted_by_recipient_at = NULL
                WHERE id = :notification_id
                  AND recipient_user_id = :user_id
                  AND deleted_by_recipient_at IS NOT NULL
            """),
            {
                "notification_id": notification_id,
                "user_id": user_id
            }
        )

    else:
        raise HTTPException(
            status_code=403,
            detail="You cannot restore this notification."
        )

    if result.rowcount == 0:
        raise HTTPException(
            status_code=400,
            detail="Notification is not in Deleted."
        )

    db.commit()

    return {
        "message": "Notification restored successfully."
    }


# =========================================================
# GET CONVERSATION
# =========================================================

@router.get("/{notification_id}/conversation")
def get_conversation(

    notification_id: int,

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    user_id = current_user_id(current_user)

    root = get_notification_access(
        db,
        notification_id,
        user_id
    )

    # -----------------------------------------------------
    # MARK OTHER USER'S REPLIES AS READ
    # -----------------------------------------------------

    db.execute(
        text("""
            INSERT IGNORE INTO notification_reply_reads
            (
                reply_id,
                user_id
            )

            SELECT
                id,
                :user_id

            FROM notification_replies

            WHERE notification_id = :notification_id
              AND sender_user_id != :user_id
        """),
        {
            "notification_id": notification_id,
            "user_id": user_id
        }
    )

    # -----------------------------------------------------
    # MARK ORIGINAL RECEIVED MESSAGE AS READ
    # -----------------------------------------------------

    if int(root["recipient_user_id"]) == user_id:

        db.execute(
            text("""
                UPDATE notifications

                SET
                    is_read = 1,
                    read_at = CURRENT_TIMESTAMP

                WHERE id = :notification_id
                  AND recipient_user_id = :user_id
            """),
            {
                "notification_id": notification_id,
                "user_id": user_id
            }
        )

    # -----------------------------------------------------
    # ROOT ATTACHMENTS
    # -----------------------------------------------------

    root_data = dict(root)

    root_data["attachments"] = get_root_attachments(
        db,
        notification_id
    )

    # -----------------------------------------------------
    # FETCH REPLIES
    # -----------------------------------------------------

    replies = db.execute(
        text("""
            SELECT

                r.id,
                r.notification_id,
                r.sender_user_id,
                r.message,
                r.created_at,

                u.full_name AS sender_name,
                u.role AS sender_role,

                CASE
                    WHEN rr.id IS NULL THEN 0
                    ELSE 1
                END AS is_read

            FROM notification_replies r

            INNER JOIN users u
                ON u.id = r.sender_user_id

            LEFT JOIN notification_reply_reads rr
                ON rr.reply_id = r.id
                AND rr.user_id = :user_id

            WHERE r.notification_id = :notification_id

            ORDER BY
                r.created_at ASC,
                r.id ASC

        """),
        {
            "notification_id": notification_id,
            "user_id": user_id
        }
    ).mappings().all()

    reply_items = []

    for reply in replies:

        reply_data = dict(reply)

        reply_data["attachments"] = get_reply_attachments(
            db,
            reply_data["id"]
        )

        reply_items.append(reply_data)

    db.commit()

    return {
        "current_user_id": user_id,
        "notification": root_data,
        "replies": reply_items
    }


# =========================================================
# SEND REPLY WITH ATTACHMENTS
# =========================================================

@router.post("/{notification_id}/reply")
async def reply_to_notification(

    notification_id: int,

    message: str = Form(""),

    attachments: list[UploadFile] = File(default=[]),

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    message = message.strip()

    if len(message) > 10000:
        raise HTTPException(
            status_code=400,
            detail="Reply is too long."
        )

    if not message and not attachments:
        raise HTTPException(
            status_code=400,
            detail="Enter a reply message or attach a file."
        )

    user_id = current_user_id(current_user)

    get_notification_access(
        db,
        notification_id,
        user_id
    )

    saved_files = []

    try:

        saved_files, file_records = await save_upload_files(
            attachments
        )

        result = db.execute(
            text("""
                INSERT INTO notification_replies
                (
                    notification_id,
                    sender_user_id,
                    message
                )
                VALUES
                (
                    :notification_id,
                    :sender_user_id,
                    :message
                )
            """),
            {
                "notification_id": notification_id,
                "sender_user_id": user_id,
                "message": message
            }
        )

        reply_id = result.lastrowid

        if file_records:

            insert_attachment_records(
                db=db,
                notification_id=notification_id,
                uploaded_by=user_id,
                file_records=file_records,
                reply_id=reply_id
            )

        db.commit()

        return {
            "message": "Reply sent successfully.",
            "reply_id": reply_id
        }

    except Exception:
        db.rollback()
        cleanup_saved_files(saved_files)
        raise


# =========================================================
# DOWNLOAD ATTACHMENT
# =========================================================

@router.get("/attachments/{attachment_id}/download")
def download_attachment(

    attachment_id: int,

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    ensure_allowed_user(current_user)

    user_id = current_user_id(current_user)

    row = db.execute(
        text("""
            SELECT

                a.original_filename,
                a.file_path,

                n.id AS notification_id

            FROM notification_attachments a

            INNER JOIN notifications n
                ON n.id = a.notification_id

            WHERE a.id = :attachment_id

              AND (
                    n.recipient_user_id = :user_id
                    OR n.created_by = :user_id
              )
        """),
        {
            "attachment_id": attachment_id,
            "user_id": user_id
        }
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Attachment not found."
        )

    # Verify that the current user is a participant.
    get_notification_access(
        db,
        row["notification_id"],
        user_id
    )

    file_path = Path(
        row["file_path"]
    ).resolve()

    upload_root = UPLOAD_DIR.resolve()

    if (
        upload_root not in file_path.parents
        or not file_path.is_file()
    ):
        raise HTTPException(
            status_code=404,
            detail="File not found."
        )

    return FileResponse(
        path=str(file_path),
        filename=row["original_filename"]
    )
