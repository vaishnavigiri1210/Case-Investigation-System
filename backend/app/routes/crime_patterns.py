
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import re

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.fir import FIR
from backend.app.models.user import User
from backend.app.security.authentication import get_current_user
from backend.app.security.data_scope import visible_fir_query


router = APIRouter(
    prefix="/api/crime-patterns",
    tags=["Crime Pattern Analysis"],
)


STOP_WORDS = {
    "the", "and", "for", "with", "from", "near",
    "into", "was", "were", "has", "had", "have",
    "that", "this", "unknown", "person", "persons",
    "suspect", "victim", "crime", "incident",
    "using", "used", "during",
}


# =========================================================
# ROLE HELPERS
# =========================================================

def role_name(user: User) -> str:
    """
    ADMIN:
        All stations.

    CHIEF_OFFICER:
        Both STATION_OFFICER and CHIEF_OFFICER role values.
        is_chief_officer is not compulsory.

    INVESTIGATOR:
        Only assigned FIRs.
    """

    role = getattr(user.role, "value", user.role)
    role = str(role or "").upper().strip()

    if role in {"STATION_OFFICER", "CHIEF_OFFICER"}:
        return "CHIEF_OFFICER"

    if role == "ADMIN":
        return "ADMIN"

    if role == "INVESTIGATOR":
        return "INVESTIGATOR"

    return role


def scoped_fir_query(db: Session, user: User):
    """
    Use centralized FIR visibility rules.

    ADMIN:
        All FIRs.

    CHIEF / STATION OFFICER:
        Own station FIRs only.

    INVESTIGATOR:
        Assigned FIRs only.
    """

    return visible_fir_query(db, user)


def require_admin(user: User):
    if role_name(user) != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Only Admin can access station comparison."
        )


def require_station(user: User):
    if user.station_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account is not assigned to a police station."
        )


# =========================================================
# ALL-TIME VISIBLE FIR COUNT
#
# ADMIN:
#   All stations, all-time.
#
# CHIEF / STATION OFFICER:
#   Own station, all-time.
#
# INVESTIGATOR:
#   Assigned FIRs, all-time.
# =========================================================

def get_all_time_total_firs(
    db: Session,
    user: User,
):
    return scoped_fir_query(
        db,
        user,
    ).count()


# =========================================================
# DATE FILTERED FIRs
#
# Used for incident-based analytics:
# - Crime category
# - Incident type
# - Weekday
# - Hourly
# - Location
# - Hotspots
# - Modus operandi
# =========================================================

def get_date_filtered_firs(
    db: Session,
    user: User,
    days: int,
):

    cutoff = datetime.utcnow() - timedelta(days=days)

    return (
        scoped_fir_query(db, user)
        .options(
            joinedload(FIR.station),
            joinedload(FIR.registered_user),
        )
        .filter(FIR.incident_date >= cutoff)
        .order_by(FIR.incident_date.desc())
        .all()
    )


# =========================================================
# REGISTRATION-DATE FILTERED FIRs
#
# Used for:
# - Admin officer registration counts
# - Monthly registration trend
#
# Uses FIR.created_at.
# =========================================================

def get_registration_filtered_firs(
    db: Session,
    user: User,
    days: int,
):

    cutoff = datetime.utcnow() - timedelta(days=days)

    return (
        scoped_fir_query(db, user)
        .filter(FIR.created_at >= cutoff)
        .order_by(FIR.created_at.desc())
        .all()
    )


# =========================================================
# ALL-TIME ASSIGNED FIRs
#
# Used for Chief / Station Officer investigator task counts.
#
# Counts currently assigned FIRs from the officer's own
# station, without restricting them to the selected date.
# =========================================================

def get_all_time_assigned_firs(
    db: Session,
    user: User,
):

    if role_name(user) != "CHIEF_OFFICER":
        return []

    require_station(user)

    return (
        scoped_fir_query(db, user)
        .filter(FIR.assigned_to.isnot(None))
        .all()
    )


# =========================================================
# OFFICER-WISE FIR / TASK ANALYSIS
#
# ADMIN:
#   Shows Chief Officers only.
#   Counts FIR registration using registered_by.
#   Uses selected registration period.
#
# CHIEF / STATION OFFICER:
#   Shows Investigators from own station only.
#   Counts currently assigned FIRs using assigned_to.
#   Uses all-time assigned FIRs.
#
# INVESTIGATOR:
#   Returns an empty list.
# =========================================================


def build_officer_registration_analysis(
    db: Session,
    registration_firs,
    user: User,
    assigned_firs=None,
):
    role = role_name(user)

    if role == "INVESTIGATOR":
        return []

    if role == "ADMIN":

        # Fetch users and normalize their roles in Python.
        # This supports both STATION_OFFICER and CHIEF_OFFICER.
        all_users = (
            db.query(User)
            .order_by(User.full_name.asc())
            .all()
        )

        officers = [
            officer
            for officer in all_users
            if role_name(officer) == "CHIEF_OFFICER"
        ]

        count_field = "registered"

        registration_counts = Counter(
            fir.registered_by
            for fir in registration_firs
            if fir.registered_by is not None
        )

    elif role == "CHIEF_OFFICER":

        require_station(user)

        station_users = (
            db.query(User)
            .filter(User.station_id == user.station_id)
            .order_by(User.full_name.asc())
            .all()
        )

        officers = [
            officer
            for officer in station_users
            if role_name(officer) == "INVESTIGATOR"
        ]

        count_field = "assigned"

        task_records = assigned_firs or []

        registration_counts = Counter(
            fir.assigned_to
            for fir in task_records
            if fir.assigned_to is not None
        )

    else:

        raise HTTPException(
            status_code=403,
            detail="You are not authorized to access officer analytics."
        )

    result = []

    for officer in officers:

        fir_count = registration_counts.get(
            officer.id,
            0
        )

        result.append({
            "officer_id": int(officer.id),
            "officer_name": officer.full_name or "Unknown Officer",
            "fir_count": int(fir_count),
            "count_type": count_field,
        })

    result.sort(
        key=lambda item: (
            -item["fir_count"],
            item["officer_name"].lower(),
        )
    )

    return result[:50]


# =========================================================
# TEMPORAL ANALYSIS
# Uses incident_date and incident_time.
# =========================================================

def build_temporal_analysis(firs):

    weekday_counts = Counter()
    hour_counts = Counter()

    weekday_order = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]

    for fir in firs:

        incident_date = fir.incident_date

        if incident_date is None:
            continue

        weekday_counts[
            incident_date.strftime("%A")
        ] += 1

        if fir.incident_time is not None:
            hour_counts[
                f"{fir.incident_time.hour:02d}:00"
            ] += 1

    return {
        "weekday": [
            {
                "day": day,
                "count": weekday_counts.get(day, 0),
            }
            for day in weekday_order
        ],

        "hourly": [
            {
                "hour": hour,
                "count": count,
            }
            for hour, count in sorted(hour_counts.items())
        ],
    }


# =========================================================
# MONTHLY FIR REGISTRATION TREND
# Uses created_at.
# =========================================================

def build_monthly_registration_trend(registration_firs):

    counts = Counter()

    for fir in registration_firs:

        if fir.created_at:
            counts[
                fir.created_at.strftime("%Y-%m")
            ] += 1

    return [
        {
            "period": month,
            "count": count,
        }
        for month, count in sorted(counts.items())
    ]


# =========================================================
# LOCATION ANALYSIS
# =========================================================

def build_location_analysis(firs):

    location_counts = Counter()
    coordinate_groups = defaultdict(list)

    for fir in firs:

        location = (
            fir.incident_location
            or fir.city
            or fir.district
            or "Location not recorded"
        )

        location_key = re.sub(
            r"\s+",
            " ",
            str(location).strip().lower(),
        )

        if not location_key:
            location_key = "location not recorded"

        location_counts[location_key] += 1

        if (
            fir.latitude is not None
            and fir.longitude is not None
        ):

            latitude = float(fir.latitude)
            longitude = float(fir.longitude)

            # Approximate coordinate grid.
            grid_lat = round(latitude, 2)
            grid_lon = round(longitude, 2)

            coordinate_groups[
                (grid_lat, grid_lon)
            ].append(fir)

    hotspots = []

    for (latitude, longitude), records in coordinate_groups.items():

        hotspots.append({
            "latitude": latitude,
            "longitude": longitude,
            "fir_count": len(records),

            "fir_ids": [
                int(record.id)
                for record in records
            ],

            "station_ids": sorted({
                int(record.station_id)
                for record in records
                if record.station_id is not None
            }),

            "label": (
                records[0].city
                or records[0].district
                or records[0].incident_location
                or "Recorded coordinate cluster"
            ),

            "method": "Rounded 0.01-degree coordinate grid",
        })

    hotspots.sort(
        key=lambda item: item["fir_count"],
        reverse=True,
    )

    return {
        "location_frequency": [
            {
                "location": location,
                "count": count,
            }
            for location, count in location_counts.most_common(20)
        ],

        "coordinate_hotspots": hotspots[:50],

        "records_without_coordinates": sum(
            1
            for fir in firs
            if (
                fir.latitude is None
                or fir.longitude is None
            )
        ),
    }


# =========================================================
# MODUS OPERANDI ANALYSIS
# =========================================================

def build_modus_analysis(firs):

    words = Counter()

    for fir in firs:

        text_value = fir.modus_operandi or ""

        tokens = re.findall(
            r"[a-zA-Z]{3,}",
            text_value.lower(),
        )

        words.update(
            token
            for token in tokens
            if token not in STOP_WORDS
        )

    return [
        {
            "keyword": word,
            "frequency": count,
        }
        for word, count in words.most_common(20)
    ]


# =========================================================
# STATION COMPARISON
# ADMIN ONLY
# =========================================================

def build_station_comparison(firs):

    grouped = defaultdict(list)

    for fir in firs:
        grouped[fir.station_id].append(fir)

    result = []

    for station_id, records in grouped.items():

        station = records[0].station

        status_counts = Counter(
            str(
                getattr(record.status, "value", record.status)
                or ""
            ).upper()
            for record in records
        )

        result.append({

            "station_id": (
                int(station_id)
                if station_id is not None
                else None
            ),

            "station_code": (
                station.station_code if station else None
            ),

            "station_name": (
                station.station_name if station else "Unknown"
            ),

            "district": (
                station.district if station else None
            ),

            "total_firs": len(records),

            "registered": status_counts.get("REGISTERED", 0),

            "under_investigation": status_counts.get(
                "UNDER_INVESTIGATION", 0
            ),

            "pending": status_counts.get("PENDING", 0),

            "solved": status_counts.get("SOLVED", 0),

            "closed": status_counts.get("CLOSED", 0),

        })

    return sorted(
        result,
        key=lambda item: item["total_firs"],
        reverse=True,
    )


# =========================================================
# MAIN OVERVIEW API
# GET /api/crime-patterns/overview?days=365
# =========================================================

@router.get("/overview")
def crime_pattern_overview(

    days: int = Query(
        default=365,
        ge=1,
        le=3650,
    ),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),

):

    role = role_name(current_user)

    if role not in {
        "ADMIN",
        "CHIEF_OFFICER",
        "INVESTIGATOR",
    }:

        raise HTTPException(
            status_code=403,
            detail="You are not authorized to access crime analytics."
        )

    # Validate station assignment.
    if role == "CHIEF_OFFICER":
        require_station(current_user)

    # -----------------------------------------------------
    # ALL-TIME TOTAL FIR COUNT
    #
    # Admin:
    #   All stations.
    #
    # Chief / Station Officer:
    #   Own station.
    #
    # Investigator:
    #   Assigned FIRs only.
    #
    # No selected-period filter is applied here.
    # -----------------------------------------------------

    all_time_total_firs = get_all_time_total_firs(
        db,
        current_user,
    )

    # -----------------------------------------------------
    # INCIDENT-DATE FILTERED RECORDS
    # Used for charts and incident analytics.
    # -----------------------------------------------------

    firs = get_date_filtered_firs(
        db,
        current_user,
        days,
    )

    # -----------------------------------------------------
    # REGISTRATION-DATE FILTERED RECORDS
    # Used for Admin registration analysis and monthly trend.
    # -----------------------------------------------------

    registration_firs = get_registration_filtered_firs(
        db,
        current_user,
        days,
    )

    # -----------------------------------------------------
    # CHIEF / STATION OFFICER ALL-TIME ASSIGNED FIRs
    # -----------------------------------------------------

    assigned_firs = get_all_time_assigned_firs(
        db,
        current_user,
    )

    incident_types = Counter(
        fir.incident_type or "Not specified"
        for fir in firs
    )

    categories = Counter(
        fir.crime_category or "Not specified"
        for fir in firs
    )

    status_counts = Counter(
        str(
            getattr(fir.status, "value", fir.status)
            or "UNKNOWN"
        ).upper()
        for fir in firs
    )

    period_total_firs = len(firs)

    # -----------------------------------------------------
    # OFFICER-WISE ANALYSIS
    #
    # Admin:
    #   Chief Officer registration counts.
    #
    # Chief / Station Officer:
    #   Investigator assigned FIR counts.
    #
    # Investigator:
    #   Empty list.
    # -----------------------------------------------------

    officer_data = build_officer_registration_analysis(
        db,
        registration_firs,
        current_user,
        assigned_firs=assigned_firs,
    )

    # -----------------------------------------------------
    # STATION REGISTERED CARD REMOVED
    #
    # Keep None for backward compatibility with existing JS.
    # Frontend should hide/remove this KPI card.
    # -----------------------------------------------------

    station_registered_total = None

    # -----------------------------------------------------
    # ADMIN STATION COMPARISON
    # -----------------------------------------------------

    station_data = (
        build_station_comparison(firs)
        if role == "ADMIN"
        else []
    )

    return {

        "status": "success",

        "role": role,

        "period_days": days,

        # All-time KPI count.
        "total_firs": all_time_total_firs,

        # Selected-period analytics count.
        "total_records": period_total_firs,

        "period_total_firs": period_total_firs,

        # Registration count within selected period.
        "registration_total": len(registration_firs),

        # Removed station-specific KPI.
        "station_total_registered": station_registered_total,

        "incident_types": [
            {
                "type": key,
                "count": value,
            }
            for key, value in incident_types.most_common(20)
        ],

        "crime_categories": [
            {
                "category": key,
                "count": value,
            }
            for key, value in categories.most_common(20)
        ],

        "officer_fir_registration": officer_data,

        "monthly_registration_trend":
            build_monthly_registration_trend(
                registration_firs
            ),

        "status_distribution": [
            {
                "status": key,
                "count": value,
            }
            for key, value in status_counts.items()
        ],

        "temporal_analysis":
            build_temporal_analysis(firs),

        "spatial_analysis":
            build_location_analysis(firs),

        "modus_operandi_patterns":
            build_modus_analysis(firs),

        "station_comparison": station_data,

        "limitations": [
            "Analysis depends on the completeness and accuracy of recorded FIR data.",
            "Total FIR KPI uses all-time role-visible FIR records.",
            "Monthly registration trends use FIR created_at.",
            "Admin officer-wise registration counts use FIR registered_by and created_at.",
            "Chief / Station Officer investigator task counts use FIR assigned_to and current assignments.",
            "Temporal incident trends use incident_date and incident_time.",
            "Coordinate hotspots use approximate rounded grid cells.",
            "Missing coordinates are not inferred.",
            "Frequency patterns do not establish causation or guilt.",
        ],
    }


# =========================================================
# STATION COMPARISON API
# ADMIN ONLY
# =========================================================

@router.get("/station-comparison")
def station_comparison(

    days: int = Query(
        default=365,
        ge=1,
        le=3650,
    ),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),

):

    require_admin(current_user)

    firs = get_date_filtered_firs(
        db,
        current_user,
        days,
    )

    return {
        "status": "success",
        "period_days": days,
        "items": build_station_comparison(firs),
    }


# =========================================================
# MODUS OPERANDI API
# =========================================================

@router.get("/modus-operandi")
def modus_operandi_analysis(

    days: int = Query(
        default=365,
        ge=1,
        le=3650,
    ),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),

):

    firs = get_date_filtered_firs(
        db,
        current_user,
        days,
    )

    return {
        "status": "success",
        "period_days": days,
        "total_records": len(firs),
        "patterns": build_modus_analysis(firs),
    }
