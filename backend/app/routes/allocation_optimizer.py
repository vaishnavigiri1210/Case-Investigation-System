import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user
from backend.app.models.user import User
from backend.app.services.investigator_allocation import (
    run_investigator_allocation,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/allocation-optimizer",
    tags=["Automatic Investigator Allocation"],
)


class AllocationRunRequest(BaseModel):
    priority_weight: float = Field(default=60.0, ge=0, le=100)
    deadline_weight: float = Field(default=40.0, ge=0, le=100)
    allocation_strategy: str = "BALANCED"


def normalize_role(role):
    if hasattr(role, "value"):
        role = role.value

    return str(role or "").strip().upper()


@router.post("/run")
def run_optimizer(
    request: AllocationRunRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = normalize_role(current_user.role)

    if role not in {
        "ADMIN",
        "STATION_OFFICER",
        "CHIEF_OFFICER",
    }:
        raise HTTPException(
            status_code=403,
            detail="Only Admin or Station Officer can run automatic task allocation.",
        )

    if role != "ADMIN" and not current_user.station_id:
        raise HTTPException(
            status_code=403,
            detail="Your account is not linked to a police station.",
        )

    try:
        request = request or AllocationRunRequest()

        result = run_investigator_allocation(
            db=db,
            optimizer_user=current_user,
            priority_weight=request.priority_weight,
            deadline_weight=request.deadline_weight,
            strategy=request.allocation_strategy,
        )

        return {
            "success": True,
            "message": (
                "Tasks were automatically allocated wherever "
                "a qualified investigator was available."
            ),
            "data": result,
        }

    except PermissionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=403,
            detail=str(exc),
        )

    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        )

    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(
            "Database error during automatic task allocation"
        )
        raise HTTPException(
            status_code=500,
            detail=(
                "Database error occurred during automatic allocation. "
                "Check the backend log."
            ),
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.exception(
            "Unexpected automatic task allocation error"
        )
        raise HTTPException(
            status_code=500,
            detail=(
                "Automatic task allocation failed. "
                "Check the backend log for the exact error."
            ),
        ) from exc