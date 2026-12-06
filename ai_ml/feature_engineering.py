
"""
Police Case Intelligence System
FIR Feature Engineering and ML Prediction

Usage:
    python -m ai_ml.feature_engineering 1 2

This module:
1. Fetches two FIR records from MySQL.
2. Fetches their associated persons and vehicles.
3. Calculates 16 model features.
4. Loads the trained ML model.
5. Returns an officer-review candidate prediction.

Prediction is only a review-prioritisation signal.
It does not establish guilt or a confirmed connection.
"""

from __future__ import annotations

import os
import sys
import re
from pathlib import Path
from datetime import datetime, date, time
from difflib import SequenceMatcher
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ai_ml.models.predict import predict_pair


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL not found. Check your project-root .env file."
    )

engine: Engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
)


# --------------------------------------------------
# 2. MODEL FEATURE ORDER
# --------------------------------------------------

FEATURE_COLUMNS = [
    "persons_similarity",
    "suspects_similarity",
    "vehicles_similarity",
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
    "station_match",
    "priority_match",
]


# --------------------------------------------------
# 3. GENERAL SIMILARITY FUNCTIONS
# --------------------------------------------------

def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    value = str(value).lower().strip()
    value = re.sub(r"\s+", " ", value)

    return value


def text_similarity(value1: Any, value2: Any) -> float | None:
    """
    Returns similarity between 0 and 1.
    Returns None if either value is unavailable.
    """

    first = normalize_text(value1)
    second = normalize_text(value2)

    if not first or not second:
        return None

    return round(
        SequenceMatcher(None, first, second).ratio(),
        4
    )


def exact_match(value1: Any, value2: Any) -> float | None:
    """
    Exact categorical comparison.
    Missing values remain unknown.
    """

    if value1 is None or value2 is None:
        return None

    first = normalize_text(value1)
    second = normalize_text(value2)

    if not first or not second:
        return None

    return float(first == second)


def jaccard_similarity(set1: set, set2: set) -> float | None:
    """
    Jaccard similarity:
        |A intersection B| / |A union B|

    Empty sets indicate unavailable relationship data.
    """

    if not set1 or not set2:
        return None

    union = set1.union(set2)

    if not union:
        return None

    intersection = set1.intersection(set2)

    return round(len(intersection) / len(union), 4)


# --------------------------------------------------
# 4. DATE AND TIME SIMILARITY
# --------------------------------------------------

def date_similarity(date1: Any, date2: Any) -> float | None:

    if not date1 or not date2:
        return None

    if isinstance(date1, datetime):
        date1 = date1.date()

    if isinstance(date2, datetime):
        date2 = date2.date()

    difference = abs((date1 - date2).days)

    # Similarity decreases as date difference increases.
    score = max(0.0, 1.0 - (difference / 365.0))

    return round(score, 4)


def time_similarity(time1: Any, time2: Any) -> float | None:

    if not time1 or not time2:
        return None

    def to_minutes(value):
        if isinstance(value, datetime):
            value = value.time()

        if isinstance(value, time):
            return value.hour * 60 + value.minute

        return None

    first = to_minutes(time1)
    second = to_minutes(time2)

    if first is None or second is None:
        return None

    difference = abs(first - second)

    # Circular 24-hour clock difference.
    difference = min(difference, 1440 - difference)

    score = max(0.0, 1.0 - (difference / 720.0))

    return round(score, 4)


# --------------------------------------------------
# 5. FETCH FIR RECORD
# --------------------------------------------------

def fetch_fir(connection, fir_id: int) -> dict:

    query = text("""
        SELECT
            id,
            fir_number,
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
        WHERE id = :fir_id
    """)

    result = connection.execute(
        query,
        {"fir_id": fir_id}
    ).mappings().first()

    if not result:
        raise ValueError(f"FIR ID {fir_id} not found.")

    return dict(result)


# --------------------------------------------------
# 6. FETCH PERSON RELATIONSHIPS
# --------------------------------------------------

def fetch_person_ids(connection, fir_id: int) -> tuple[set, set]:

    query = text("""
        SELECT person_id, person_role
        FROM fir_persons
        WHERE fir_id = :fir_id
    """)

    rows = connection.execute(
        query,
        {"fir_id": fir_id}
    ).mappings().all()

    all_persons = set()
    suspects = set()

    for row in rows:

        person_id = row["person_id"]
        role = row["person_role"]

        all_persons.add(person_id)

        if role in ("SUSPECT", "ACCUSED"):
            suspects.add(person_id)

    return all_persons, suspects


# --------------------------------------------------
# 7. FETCH VEHICLE RELATIONSHIPS
# --------------------------------------------------

def fetch_vehicle_ids(connection, fir_id: int) -> set:

    query = text("""
        SELECT vehicle_id
        FROM fir_vehicles
        WHERE fir_id = :fir_id
    """)

    rows = connection.execute(
        query,
        {"fir_id": fir_id}
    ).mappings().all()

    return {
        row["vehicle_id"]
        for row in rows
    }


# --------------------------------------------------
# 8. CALCULATE ALL 16 FEATURES
# --------------------------------------------------

def calculate_features(
    connection,
    fir1_id: int,
    fir2_id: int
) -> dict[str, float]:

    fir1 = fetch_fir(connection, fir1_id)
    fir2 = fetch_fir(connection, fir2_id)

    persons1, suspects1 = fetch_person_ids(
        connection, fir1_id
    )

    persons2, suspects2 = fetch_person_ids(
        connection, fir2_id
    )

    vehicles1 = fetch_vehicle_ids(
        connection, fir1_id
    )

    vehicles2 = fetch_vehicle_ids(
        connection, fir2_id
    )

    # Raw comparisons. None means information is unavailable.
    raw_features = {
        "persons_similarity": jaccard_similarity(
            persons1, persons2
        ),

        "suspects_similarity": jaccard_similarity(
            suspects1, suspects2
        ),

        "vehicles_similarity": jaccard_similarity(
            vehicles1, vehicles2
        ),

        "location_similarity": text_similarity(
            fir1["incident_location"],
            fir2["incident_location"]
        ),

        "city_match": exact_match(
            fir1["city"],
            fir2["city"]
        ),

        "district_match": exact_match(
            fir1["district"],
            fir2["district"]
        ),

        "modus_operandi_similarity": text_similarity(
            fir1["modus_operandi"],
            fir2["modus_operandi"]
        ),

        "incident_type_match": exact_match(
            fir1["incident_type"],
            fir2["incident_type"]
        ),

        "crime_category_match": exact_match(
            fir1["crime_category"],
            fir2["crime_category"]
        ),

        "description_similarity": text_similarity(
            fir1["description"],
            fir2["description"]
        ),

        "incident_time_similarity": time_similarity(
            fir1["incident_time"],
            fir2["incident_time"]
        ),

        "incident_date_similarity": date_similarity(
            fir1["incident_date"],
            fir2["incident_date"]
        ),

        "station_match": exact_match(
            fir1["station_id"],
            fir2["station_id"]
        ),

        "priority_match": exact_match(
            fir1["priority"],
            fir2["priority"]
        ),
    }

    # Count unavailable comparisons.
    missing_count = sum(
        1 for value in raw_features.values()
        if value is None
    )

    available_count = len(raw_features) - missing_count

    available_ratio = (
        available_count / len(raw_features)
    )

    # The model requires numeric inputs.
    # Missing comparisons are represented as 0 and separately
    # accounted for through missing_feature_count.
    features = {
        name: (
            0.0 if value is None else float(value)
        )
        for name, value in raw_features.items()
    }

    features["available_feature_ratio"] = round(
        available_ratio, 4
    )

    features["missing_feature_count"] = float(
        missing_count
    )

    # Ensure exact expected model order.
    return {
        name: features[name]
        for name in FEATURE_COLUMNS
    }


# --------------------------------------------------
# 9. PREDICT FIR PAIR
# --------------------------------------------------

def predict_fir_pair(
    fir1_id: int,
    fir2_id: int
) -> dict:

    if fir1_id == fir2_id:
        raise ValueError(
            "Please provide two different FIR IDs."
        )

    with engine.connect() as connection:

        fir1 = fetch_fir(connection, fir1_id)
        fir2 = fetch_fir(connection, fir2_id)

        features = calculate_features(
            connection,
            fir1_id,
            fir2_id
        )

    prediction = predict_pair(features)

    return {
        "fir_1": {
            "id": fir1["id"],
            "fir_number": fir1["fir_number"],
        },

        "fir_2": {
            "id": fir2["id"],
            "fir_number": fir2["fir_number"],
        },

        "features": features,

        "prediction": prediction,
    }


# --------------------------------------------------
# 10. DISPLAY RESULT
# --------------------------------------------------

def main():

    if len(sys.argv) != 3:
        print(
            "\nUsage:\n"
            "python -m ai_ml.feature_engineering "
            "<FIR_ID_1> <FIR_ID_2>\n"
        )
        return

    try:

        fir1_id = int(sys.argv[1])
        fir2_id = int(sys.argv[2])

        result = predict_fir_pair(
            fir1_id,
            fir2_id
        )

        print("\n========== FIR PAIR PREDICTION ==========\n")

        print(
            f"FIR 1: {result['fir_1']['fir_number']}"
        )

        print(
            f"FIR 2: {result['fir_2']['fir_number']}"
        )

        print("\n---------- FEATURES ----------")

        for name, value in result["features"].items():
            print(f"{name}: {value}")

        print("\n---------- ML PREDICTION ----------")

        prediction = result["prediction"]

        print(
            "Candidate for officer review:",
            prediction["candidate_for_officer_review"]
        )

        print(
            "Model probability:",
            prediction["model_probability"]
        )

        print(
            "Model:",
            prediction["model_name"]
        )

        print("\nWarning:")
        print(prediction["warning"])

        print("\n=========================================\n")

    except Exception as error:

        print("\nPrediction failed:")
        print(str(error))


if __name__ == "__main__":
    main()
