
"""Centralized role-based FIR visibility rules.

ADMIN:
    Can access FIRs from all stations.

STATION_OFFICER / CHIEF_OFFICER:
    Can access FIRs belonging to their own station.

INVESTIGATOR:
    Can access only FIRs assigned to the logged-in investigator.
"""

from fastapi import HTTPException
from backend.app.models.fir import FIR


def normalize_role(user):
    """
    Normalize the user's role into a consistent uppercase string.
    """

    role = getattr(user.role, "value", user.role)

    return str(role or "").upper().strip()


def visible_fir_query(db, user):
    """
    Return a role-scoped FIR query.

    This function is the centralized source of FIR visibility
    for the application.
    """

    role = normalize_role(user)

    query = db.query(FIR)

    # -----------------------------------------------------
    # ADMIN
    # -----------------------------------------------------

    if role == "ADMIN":
        return query

    # -----------------------------------------------------
    # CHIEF OFFICER / STATION OFFICER
    # -----------------------------------------------------

    if role in {"STATION_OFFICER", "CHIEF_OFFICER"}:

        if user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station."
            )

        return query.filter(
            FIR.station_id == user.station_id
        )

    # -----------------------------------------------------
    # INVESTIGATOR
    # -----------------------------------------------------

    if role == "INVESTIGATOR":

        return query.filter(
            FIR.assigned_to == user.id
        )

    # -----------------------------------------------------
    # UNAUTHORIZED ROLE
    # -----------------------------------------------------

    raise HTTPException(
        status_code=403,
        detail="You are not authorized to access this data."
    )


def visible_fir_ids(db, user):
    """
    Return a subquery containing only FIR IDs visible
    to the currently logged-in user.
    """

    return (
        visible_fir_query(db, user)
        .with_entities(FIR.id)
        .subquery()
    )
