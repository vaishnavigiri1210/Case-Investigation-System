
from __future__ import annotations

import math
import re
import os
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


# Entity features: explanation only. Never ML inputs.
ENTITY_FEATURE_COLUMNS = [
    "persons_similarity",
    "suspects_similarity",
    "vehicles_similarity",
]

# V3: station_match is also explanation-only.
EXPLANATION_ONLY_COLUMNS = ENTITY_FEATURE_COLUMNS + [
    "station_match",
]

# V3 model inputs: station_match deliberately excluded.
MODEL_FEATURE_COLUMNS = [
    "location_similarity",
    "city_match",
    "district_match",
    "modus_operandi_similarity",
    "incident_type_match",
    "crime_category_match",
    "description_similarity",
    "incident_time_similarity",
    "incident_date_similarity",
    "available_feature_ratio",
    "missing_feature_count",
    "priority_match",
]

ALL_FEATURE_COLUMNS = (
    MODEL_FEATURE_COLUMNS + EXPLANATION_ONLY_COLUMNS
)


def get_database_engine() -> Engine:
    """Create a SQLAlchemy engine using the project .env."""

    database_url = os.getenv("DATABASE_URL")

    if database_url:
        url = make_url(database_url)
    else:
        user = os.getenv("DB_USER", "root")
        password = os.getenv("DB_PASSWORD", "")
        host = os.getenv("DB_HOST", "localhost")
        port = os.getenv("DB_PORT", "3306")
        database = os.getenv("DB_NAME", "case-system")

        url = make_url(
            f"mysql+pymysql://{user}:{password}"
            f"@{host}:{port}/{database}"
        )

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=False,
    )


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    value = str(value).lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value


def has_value(value: Any) -> bool:
    """Treat None, empty strings and whitespace as missing."""

    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    return True


def tokenize(value: Any) -> set[str]:
    normalized = normalize_text(value)

    if not normalized:
        return set()

    return {
        token
        for token in normalized.split()
        if len(token) > 1
    }


def text_similarity(value_a: Any, value_b: Any) -> float:
    tokens_a = tokenize(value_a)
    tokens_b = tokenize(value_b)

    if not tokens_a or not tokens_b:
        return 0.0

    union = tokens_a | tokens_b

    if not union:
        return 0.0

    return len(tokens_a & tokens_b) / len(union)


def set_similarity(set_a: set, set_b: set) -> float:
    """Jaccard similarity. Empty sets mean unknown, not a match."""

    if not set_a or not set_b:
        return 0.0

    union = set_a | set_b

    if not union:
        return 0.0

    return len(set_a & set_b) / len(union)


def values_match(value_a: Any, value_b: Any) -> float:
    if not has_value(value_a) or not has_value(value_b):
        return 0.0

    a = normalize_text(value_a)
    b = normalize_text(value_b)

    if not a or not b:
        return 0.0

    return float(a == b)


def parse_datetime(value: Any):
    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, date):
        return datetime.combine(value, time.min)

    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.strip())
        except ValueError:
            return None

    return None


def parse_time(value: Any):
    if value is None:
        return None

    if isinstance(value, time):
        return value

    if isinstance(value, datetime):
        return value.time()

    if isinstance(value, str):
        try:
            return time.fromisoformat(value.strip())
        except ValueError:
            return None

    return None


def date_similarity(value_a: Any, value_b: Any) -> float:
    date_a = parse_datetime(value_a)
    date_b = parse_datetime(value_b)

    if date_a is None or date_b is None:
        return 0.0

    days_difference = abs(
        (date_a.date() - date_b.date()).days
    )

    return math.exp(-days_difference / 365.0)


def time_similarity(value_a: Any, value_b: Any) -> float:
    time_a = parse_time(value_a)
    time_b = parse_time(value_b)

    if time_a is None or time_b is None:
        return 0.0

    minutes_a = time_a.hour * 60 + time_a.minute
    minutes_b = time_b.hour * 60 + time_b.minute

    difference = abs(minutes_a - minutes_b)
    circular_difference = min(difference, 1440 - difference)

    return max(
        0.0,
        1.0 - (circular_difference / 720.0),
    )


def get_person_ids(
    fir_id: int,
    fir_person_rows: list[dict],
) -> tuple[set[int], set[int]]:
    all_person_ids = set()
    suspect_ids = set()

    for row in fir_person_rows:
        if int(row["fir_id"]) != int(fir_id):
            continue

        person_id = int(row["person_id"])
        role = str(row["person_role"] or "").upper()

        all_person_ids.add(person_id)

        if role in {"SUSPECT", "ACCUSED"}:
            suspect_ids.add(person_id)

    return all_person_ids, suspect_ids


def get_vehicle_ids(
    fir_id: int,
    fir_vehicle_rows: list[dict],
) -> set[int]:
    return {
        int(row["vehicle_id"])
        for row in fir_vehicle_rows
        if int(row["fir_id"]) == int(fir_id)
    }


def build_pair_features(
    fir_a: dict,
    fir_b: dict,
    fir_person_rows: list[dict],
    fir_vehicle_rows: list[dict],
) -> dict[str, float]:
    """
    Single source of truth for training and prediction.

    V3:
    - station_match is explanation-only.
    - station information is excluded from available_feature_ratio.
    - Model receives no direct or indirect station-match feature.
    """

    fir_a_id = int(fir_a["id"])
    fir_b_id = int(fir_b["id"])

    persons_a, suspects_a = get_person_ids(
        fir_a_id, fir_person_rows
    )
    persons_b, suspects_b = get_person_ids(
        fir_b_id, fir_person_rows
    )

    vehicles_a = get_vehicle_ids(
        fir_a_id, fir_vehicle_rows
    )
    vehicles_b = get_vehicle_ids(
        fir_b_id, fir_vehicle_rows
    )

    # Contextual similarities.
    location_similarity = text_similarity(
        fir_a.get("incident_location"),
        fir_b.get("incident_location"),
    )

    city_match = values_match(
        fir_a.get("city"),
        fir_b.get("city"),
    )

    district_match = values_match(
        fir_a.get("district"),
        fir_b.get("district"),
    )

    modus_similarity = text_similarity(
        fir_a.get("modus_operandi"),
        fir_b.get("modus_operandi"),
    )

    incident_type_match = values_match(
        fir_a.get("incident_type"),
        fir_b.get("incident_type"),
    )

    category_match = values_match(
        fir_a.get("crime_category"),
        fir_b.get("crime_category"),
    )

    description_similarity = text_similarity(
        fir_a.get("description"),
        fir_b.get("description"),
    )

    incident_time_similarity = time_similarity(
        fir_a.get("incident_time"),
        fir_b.get("incident_time"),
    )

    incident_date_similarity = date_similarity(
        fir_a.get("incident_date"),
        fir_b.get("incident_date"),
    )

    priority_match = values_match(
        fir_a.get("priority"),
        fir_b.get("priority"),
    )

    # Ten completeness checks. Station ID is intentionally excluded.
    available_checks = [
        (
            has_value(fir_a.get("incident_location"))
            and has_value(fir_b.get("incident_location"))
        ),
        (
            has_value(fir_a.get("city"))
            and has_value(fir_b.get("city"))
        ),
        (
            has_value(fir_a.get("district"))
            and has_value(fir_b.get("district"))
        ),
        (
            has_value(fir_a.get("modus_operandi"))
            and has_value(fir_b.get("modus_operandi"))
        ),
        (
            has_value(fir_a.get("incident_type"))
            and has_value(fir_b.get("incident_type"))
        ),
        (
            has_value(fir_a.get("crime_category"))
            and has_value(fir_b.get("crime_category"))
        ),
        (
            has_value(fir_a.get("description"))
            and has_value(fir_b.get("description"))
        ),
        (
            parse_time(fir_a.get("incident_time")) is not None
            and parse_time(fir_b.get("incident_time")) is not None
        ),
        (
            parse_datetime(fir_a.get("incident_date")) is not None
            and parse_datetime(fir_b.get("incident_date")) is not None
        ),
        (
            has_value(fir_a.get("priority"))
            and has_value(fir_b.get("priority"))
        ),
    ]

    available_count = sum(available_checks)
    total_checks = len(available_checks)

    features = {
        # ML model features.
        "location_similarity": location_similarity,
        "city_match": city_match,
        "district_match": district_match,
        "modus_operandi_similarity": modus_similarity,
        "incident_type_match": incident_type_match,
        "crime_category_match": category_match,
        "description_similarity": description_similarity,
        "incident_time_similarity": incident_time_similarity,
        "incident_date_similarity": incident_date_similarity,
        "available_feature_ratio": (
            available_count / total_checks
            if total_checks else 0.0
        ),
        "missing_feature_count": float(
            total_checks - available_count
        ),
        "priority_match": priority_match,

        # Explanation-only features.
        "persons_similarity": set_similarity(
            persons_a, persons_b
        ),
        "suspects_similarity": set_similarity(
            suspects_a, suspects_b
        ),
        "vehicles_similarity": set_similarity(
            vehicles_a, vehicles_b
        ),
        "station_match": values_match(
            fir_a.get("station_id"),
            fir_b.get("station_id"),
        ),
    }

    return {
        key: float(value)
        for key, value in features.items()
    }


def fetch_all_training_data(engine: Engine):
    """Read-only SELECT queries."""

    with engine.connect() as connection:
        firs = [
            dict(row)
            for row in connection.execute(
                text("""
                    SELECT
                        id,
                        station_id,
                        title,
                        description,
                        incident_type,
                        crime_category,
                        incident_date,
                        incident_time,
                        incident_location,
                        city,
                        district,
                        modus_operandi,
                        priority
                    FROM firs
                    ORDER BY id
                """)
            ).mappings().all()
        ]

        fir_persons = [
            dict(row)
            for row in connection.execute(
                text("""
                    SELECT fir_id, person_id, person_role
                    FROM fir_persons
                """)
            ).mappings().all()
        ]

        fir_vehicles = [
            dict(row)
            for row in connection.execute(
                text("""
                    SELECT fir_id, vehicle_id
                    FROM fir_vehicles
                """)
            ).mappings().all()
        ]

    return firs, fir_persons, fir_vehicles


def fetch_one_fir_pair(
    engine: Engine,
    fir_id_a: int,
    fir_id_b: int,
):
    """Fetch two existing FIRs and links using SELECT only."""

    with engine.connect() as connection:
        fir_rows = connection.execute(
            text("""
                SELECT
                    id,
                    station_id,
                    title,
                    description,
                    incident_type,
                    crime_category,
                    incident_date,
                    incident_time,
                    incident_location,
                    city,
                    district,
                    modus_operandi,
                    priority
                FROM firs
                WHERE id IN (:id_a, :id_b)
            """),
            {
                "id_a": fir_id_a,
                "id_b": fir_id_b,
            },
        ).mappings().all()

        firs_by_id = {
            int(row["id"]): dict(row)
            for row in fir_rows
        }

        if fir_id_a not in firs_by_id:
            raise ValueError(
                f"FIR ID {fir_id_a} was not found."
            )

        if fir_id_b not in firs_by_id:
            raise ValueError(
                f"FIR ID {fir_id_b} was not found."
            )

        fir_persons = [
            dict(row)
            for row in connection.execute(
                text("""
                    SELECT fir_id, person_id, person_role
                    FROM fir_persons
                    WHERE fir_id IN (:id_a, :id_b)
                """),
                {
                    "id_a": fir_id_a,
                    "id_b": fir_id_b,
                },
            ).mappings().all()
        ]

        fir_vehicles = [
            dict(row)
            for row in connection.execute(
                text("""
                    SELECT fir_id, vehicle_id
                    FROM fir_vehicles
                    WHERE fir_id IN (:id_a, :id_b)
                """),
                {
                    "id_a": fir_id_a,
                    "id_b": fir_id_b,
                },
            ).mappings().all()
        ]

    return (
        firs_by_id[fir_id_a],
        firs_by_id[fir_id_b],
        fir_persons,
        fir_vehicles,
    )
