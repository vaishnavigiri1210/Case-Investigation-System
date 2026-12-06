
from pathlib import Path
from uuid import uuid4
import re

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
    prefix="/api/profile",
    tags=["My Profile"]
)


# =========================================================
# CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]

PROFILE_UPLOAD_DIR = (
    PROJECT_ROOT / "uploads" / "profile_photos"
)

PROFILE_UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)

DEFAULT_AVATAR = (
    PROJECT_ROOT
    / "frontend"
    / "assets"
    / "images"
    / "default-avatar.svg"
)

ALLOWED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}

MAX_FILE_SIZE = 5 * 1024 * 1024

PROFILE_IMAGE_COLUMN = "profile_image_path"


# =========================================================
# HELPERS
# =========================================================

def get_user_id(user):
    return int(user.id)


def get_role(user):
    role = getattr(user, "role", "")
    return str(getattr(role, "value", role)).upper()


def get_safe_photo_path(filename):

    if not filename:
        return None

    safe_name = Path(str(filename)).name

    if safe_name != str(filename).replace("\\", "/").split("/")[-1]:
        return None

    photo_path = (
        PROFILE_UPLOAD_DIR / safe_name
    ).resolve()

    upload_root = PROFILE_UPLOAD_DIR.resolve()

    if upload_root not in photo_path.parents:
        return None

    return photo_path


def get_profile_user(db, user_id):

    row = db.execute(
        text("""
            SELECT
                u.id,
                u.full_name,
                u.email,
                u.phone_number,
                u.badge_number,
                u.role,
                u.station_id,
                u.is_active,
                u.last_login,
                u.profile_image_path AS profile_photo,
                s.station_name

            FROM users u

            LEFT JOIN stations s
                ON s.id = u.station_id

            WHERE u.id = :user_id

            LIMIT 1
        """),
        {
            "user_id": user_id
        }
    ).mappings().first()

    if not row:

        raise HTTPException(
            status_code=404,
            detail="Profile not found."
        )

    return row


def profile_response(row):

    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "phone_number": row["phone_number"],
        "badge_number": row["badge_number"],
        "role": (
            getattr(row["role"], "value", row["role"])
            if row["role"] is not None
            else None
        ),
        "station_id": row["station_id"],
        "station_name": row["station_name"],
        "is_active": bool(row["is_active"]),
        "last_login": (
            row["last_login"].isoformat()
            if row["last_login"]
            else None
        ),
        "profile_photo": row["profile_photo"],
        "profile_photo_url": "/api/profile/me/photo"
    }


def validate_image(content, extension):

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Selected image is empty."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail="Profile image must be under 5 MB."
        )

    valid_signatures = {
        ".jpg": (b"\xff\xd8\xff",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".png": (b"\x89PNG\r\n\x1a\n",),
        ".webp": (b"RIFF",)
    }

    signatures = valid_signatures.get(extension)

    if not signatures or not any(
        content.startswith(signature)
        for signature in signatures
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid image file."
        )

    if (
        extension == ".webp"
        and content[8:12] != b"WEBP"
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid WEBP image."
        )


def delete_old_photo(filename):

    old_path = get_safe_photo_path(filename)

    if old_path and old_path.is_file():

        try:
            old_path.unlink()

        except OSError:
            pass


# =========================================================
# GET MY PROFILE
# =========================================================

@router.get("/me")
def get_my_profile(

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    row = get_profile_user(
        db,
        get_user_id(current_user)
    )

    return profile_response(row)


# =========================================================
# UPDATE MY PROFILE
# =========================================================

@router.patch("/me")
def update_my_profile(

    full_name: str | None = Form(None),
    email: str | None = Form(None),
    phone_number: str | None = Form(None),

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    user_id = get_user_id(current_user)

    get_profile_user(db, user_id)

    updates = {}

    # -----------------------------------------------------
    # FULL NAME
    # -----------------------------------------------------

    if full_name is not None:

        full_name = full_name.strip()

        if not full_name or len(full_name) > 150:

            raise HTTPException(
                status_code=400,
                detail="Full name must contain 1 to 150 characters."
            )

        updates["full_name"] = full_name

    # -----------------------------------------------------
    # EMAIL
    # -----------------------------------------------------

    if email is not None:

        email = email.strip().lower()

        if len(email) > 180 or not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email
        ):

            raise HTTPException(
                status_code=400,
                detail="Enter a valid email address."
            )

        duplicate = db.execute(
            text("""
                SELECT id
                FROM users
                WHERE LOWER(email) = :email
                  AND id != :user_id
                LIMIT 1
            """),
            {
                "email": email,
                "user_id": user_id
            }
        ).first()

        if duplicate:

            raise HTTPException(
                status_code=409,
                detail="This email is already registered."
            )

        updates["email"] = email

    # -----------------------------------------------------
    # PHONE NUMBER
    # -----------------------------------------------------

    if phone_number is not None:

        phone_number = phone_number.strip()

        if phone_number and not re.fullmatch(
            r"[0-9+\-\s()]{7,20}",
            phone_number
        ):

            raise HTTPException(
                status_code=400,
                detail="Enter a valid phone number."
            )

        updates["phone_number"] = phone_number or None

    # -----------------------------------------------------
    # UPDATE LOGGED-IN USER ONLY
    # -----------------------------------------------------

    if updates:

        set_clause = ", ".join(
            f"{column} = :{column}"
            for column in updates
        )

        updates["user_id"] = user_id

        try:

            db.execute(
                text(f"""
                    UPDATE users
                    SET {set_clause}
                    WHERE id = :user_id
                """),
                updates
            )

            db.commit()

        except Exception:

            db.rollback()
            raise

    updated = get_profile_user(db, user_id)

    return {
        "message": "Profile updated successfully.",
        "profile": profile_response(updated)
    }


# =========================================================
# UPLOAD / CHANGE PROFILE PHOTO
# =========================================================

@router.post("/me/photo")
async def upload_profile_photo(

    photo: UploadFile = File(...),

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    user_id = get_user_id(current_user)

    existing = get_profile_user(db, user_id)

    filename = Path(
        photo.filename or "profile"
    ).name

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:

        raise HTTPException(
            status_code=400,
            detail="Only JPG, JPEG, PNG and WEBP images are allowed."
        )

    try:

        content = await photo.read(
            MAX_FILE_SIZE + 1
        )

    finally:

        await photo.close()

    validate_image(content, extension)

    stored_name = (
        f"{uuid4().hex}{extension}"
    )

    destination = (
        PROFILE_UPLOAD_DIR / stored_name
    )

    old_filename = existing["profile_photo"]

    try:

        destination.write_bytes(content)

        # IMPORTANT:
        # Actual database column is profile_image_path.

        db.execute(
            text("""
                UPDATE users
                SET profile_image_path = :profile_image_path
                WHERE id = :user_id
            """),
            {
                "profile_image_path": stored_name,
                "user_id": user_id
            }
        )

        db.commit()

    except Exception:

        db.rollback()

        destination.unlink(missing_ok=True)

        raise

    # Delete old photo only after successful DB update.

    if old_filename and old_filename != stored_name:

        delete_old_photo(old_filename)

    return {
        "message": "Profile photo updated successfully.",
        "profile_photo": stored_name,
        "profile_photo_url": "/api/profile/me/photo"
    }


# =========================================================
# GET MY PROFILE PHOTO
# =========================================================

@router.get("/me/photo")
def get_my_profile_photo(

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    row = get_profile_user(
        db,
        get_user_id(current_user)
    )

    filename = row["profile_photo"]

    if filename:

        photo_path = get_safe_photo_path(filename)

        if photo_path and photo_path.is_file():

            return FileResponse(
                path=str(photo_path),
                headers={
                    "Cache-Control": "no-store, max-age=0",
                    "Pragma": "no-cache"
                }
            )

    # -----------------------------------------------------
    # DEFAULT AVATAR
    # -----------------------------------------------------

    if DEFAULT_AVATAR.is_file():

        return FileResponse(
            path=str(DEFAULT_AVATAR),
            media_type="image/svg+xml",
            headers={
                "Cache-Control": "no-store, max-age=0",
                "Pragma": "no-cache"
            }
        )

    raise HTTPException(
        status_code=404,
        detail="Default profile image not found."
    )


# =========================================================
# REMOVE MY PROFILE PHOTO
# =========================================================

@router.delete("/me/photo")
def remove_profile_photo(

    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)

):

    user_id = get_user_id(current_user)

    row = get_profile_user(db, user_id)

    old_filename = row["profile_photo"]

    try:

        db.execute(
            text("""
                UPDATE users
                SET profile_image_path = NULL
                WHERE id = :user_id
            """),
            {
                "user_id": user_id
            }
        )

        db.commit()

    except Exception:

        db.rollback()
        raise

    # Delete the old physical file after DB commit.

    if old_filename:
        delete_old_photo(old_filename)

    return {
        "message": "Profile photo removed successfully.",
        "profile_photo": None,
        "profile_photo_url": "/api/profile/me/photo"
    }
