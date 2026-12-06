
from datetime import datetime, timedelta

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)

from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.user import User

from backend.app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    PasswordChangeRequest,
    UserResponse,
)

from backend.app.security.authentication import (
    create_access_token,
    get_current_user,
    get_password_hash,
    verify_password,
)

from backend.app.services.audit_service import create_audit_log


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


MAX_LOGIN_ATTEMPTS = 5
ACCOUNT_LOCK_MINUTES = 15


# =========================================================
# LOGIN - EMAIL OR BADGE NUMBER
# =========================================================

@router.post(
    "/login",
    response_model=LoginResponse,
)
def login(

    login_data: LoginRequest,

    request: Request,

    db: Session = Depends(get_db),

):

    identifier = (
        login_data.identifier
        or login_data.email
        or ""
    ).strip()

    user = db.query(User).filter(
        or_(
            User.email == identifier.lower(),
            User.badge_number == identifier,
        )
    ).first()

    if user is None:

        create_audit_log(
            db=db,
            action="LOGIN_FAILED",
            entity_type="AUTHENTICATION",
            description=(
                "Login attempt failed for an unknown account."
            ),
            request=request,
        )

        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/badge number or password.",
        )

    if not user.is_active:

        create_audit_log(
            db=db,
            action="LOGIN_BLOCKED",
            user_id=user.id,
            entity_type="AUTHENTICATION",
            description=(
                "Login blocked because the account is inactive."
            ),
            request=request,
        )

        db.commit()

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive.",
        )

    now = datetime.utcnow()

    if user.locked_until and user.locked_until > now:

        create_audit_log(
            db=db,
            action="LOGIN_LOCKED",
            user_id=user.id,
            entity_type="AUTHENTICATION",
            description=(
                "Login attempt made while the account was locked."
            ),
            request=request,
        )

        db.commit()

        remaining = int(
            (user.locked_until - now).total_seconds() / 60
        ) + 1

        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=(
                "Account temporarily locked. "
                f"Try again in approximately {remaining} minute(s)."
            ),
        )

    # Clear expired lock.
    if user.locked_until and user.locked_until <= now:

        user.locked_until = None
        user.failed_login_attempts = 0

    # Verify password.
    if not verify_password(
        login_data.password,
        user.password_hash,
    ):

        user.failed_login_attempts = (
            user.failed_login_attempts or 0
        ) + 1

        if user.failed_login_attempts >= MAX_LOGIN_ATTEMPTS:

            user.locked_until = (
                now + timedelta(
                    minutes=ACCOUNT_LOCK_MINUTES
                )
            )

            action = "LOGIN_LOCKED"

            description = (
                "Account temporarily locked after reaching "
                "the failed login attempt limit."
            )

        else:

            action = "LOGIN_FAILED"

            description = (
                "Invalid password login attempt."
            )

        create_audit_log(
            db=db,
            action=action,
            user_id=user.id,
            entity_type="AUTHENTICATION",
            description=description,
            request=request,
        )

        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/badge number or password.",
        )

    # Successful login.
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = now

    create_audit_log(
        db=db,
        action="LOGIN_SUCCESS",
        user_id=user.id,
        entity_type="AUTHENTICATION",
        description="User logged in successfully.",
        request=request,
    )

    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "role": user.role,
            "station_id": (
                str(user.station_id)
                if user.station_id is not None
                else None
            ),
        }
    )

    db.commit()
    db.refresh(user)

    return LoginResponse(
        access_token=access_token,
        refresh_token="",
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


# =========================================================
# CURRENT USER
# =========================================================

@router.get(
    "/me",
    response_model=UserResponse,
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):

    return current_user


# =========================================================
# CHANGE OWN PASSWORD
# =========================================================

@router.post("/change-password")
def change_password(

    payload: PasswordChangeRequest,

    request: Request,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),

):

    if not verify_password(
        payload.current_password,
        current_user.password_hash,
    ):

        raise HTTPException(
            status_code=400,
            detail="Current password is incorrect.",
        )

    if payload.current_password == payload.new_password:

        raise HTTPException(
            status_code=422,
            detail=(
                "New password must be different "
                "from current password."
            ),
        )

    current_user.password_hash = get_password_hash(
        payload.new_password
    )

    create_audit_log(
        db=db,
        action="PASSWORD_CHANGED",
        user_id=current_user.id,
        entity_type="USER",
        entity_id=current_user.id,
        description="User changed their own password.",
        request=request,
    )

    db.commit()

    return {
        "message": (
            "Password changed successfully. "
            "Use your new password for the next login."
        )
    }
