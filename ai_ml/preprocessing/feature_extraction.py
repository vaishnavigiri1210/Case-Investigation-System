
from __future__ import annotations

import math
import re
from datetime import date, datetime, time
from typing import Any


# =========================================================
# 1. FEATURE DEFINITIONS
# =========================================================

FEATURE_COLUMNS = [
    "persons_similarity",
    "suspects_similarity",
    "vehicles_similarity",
    "evidence_hash_similarity",
    "evidence_title_similarity",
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
]


# =========================================================
# 2. NORMALIZATION
# =========================================================

def normalize(value: Any) -> str:
    if value is None:
        return ""

    value = str(value).strip().lower()
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"[^\w\s]", "", value)

    return value.strip()


def tokenize(value: Any) -> set[str]:
    if not value:
        return set()

    return {
        token
        for token in re.findall(
            r"\w+",
            str(value).lower(),
        )
        if len(token) > 1
    }


# =========================================================
# 3. SIMILARITY FUNCTIONS
# =========================================================

def jaccard_similarity(
    values_1: set[str],
    values_2: set[str],
) -> float:

    if not values_1 or not values_2:
        return 0.0

    union = values_1.union(values_2)

    if not union:
        return 0.0

    intersection = values_1.intersection(values_2)

    return len(intersection) / len(union)


def text_similarity(
    value_1: Any,
    value_2: Any,
) -> float:

    return jaccard_similarity(
        tokenize(value_1),
        tokenize(value_2),
    )


def exact_match(
    value_1: Any,
    value_2: Any,
) -> float:

    first = normalize(value_1)
    second = normalize(value_2)

    if not first or not second:
        return 0.0

    return float(first == second)


# =========================================================
# 4. PERSON FEATURES
# =========================================================

def extract_persons(fir) -> set[str]:

    values = set()

    for relation in getattr(fir, "fir_persons", None) or []:

        person = getattr(relation, "person", None)

        if not person:
            continue

        for value in [
            getattr(person, "full_name", None),
            getattr(person, "alias_name", None),
        ]:
            normalized = normalize(value)

            if normalized:
                values.add(normalized)

    return values


def extract_suspects(fir) -> set[str]:

    values = set()

    for relation in getattr(fir, "fir_persons", None) or []:

        role = getattr(relation, "person_role", None)
        role = getattr(role, "value", role)

        if role != "SUSPECT":
            continue

        person = getattr(relation, "person", None)

        if not person:
            continue

        for value in [
            getattr(person, "full_name", None),
            getattr(person, "alias_name", None),
        ]:
            normalized = normalize(value)

            if normalized:
                values.add(normalized)

    return values


# =========================================================
# 5. VEHICLE FEATURES
# =========================================================

def extract_vehicles(fir) -> set[str]:

    values = set()

    for relation in getattr(fir, "fir_vehicles", None) or []:

        vehicle = getattr(relation, "vehicle", None)

        if not vehicle:
            continue

        registration = normalize(
            getattr(vehicle, "registration_number", None)
        )

        if registration:
            values.add(registration)

    return values


# =========================================================
# 6. EVIDENCE FEATURES
# =========================================================

def extract_evidence_hashes(fir) -> set[str]:

    values = set()

    for evidence in getattr(fir, "evidence_records", None) or []:

        file_hash = normalize(
            getattr(evidence, "file_hash", None)
        )

        if file_hash:
            values.add(file_hash)

    return values


def extract_evidence_titles(fir) -> set[str]:

    values = set()

    for evidence in getattr(fir, "evidence_records", None) or []:

        title = normalize(
            getattr(evidence, "evidence_title", None)
        )

        if title:
            values.add(title)

    return values


# =========================================================
# 7. LOCATION FEATURES
# =========================================================

def extract_locations(fir) -> set[str]:

    values = set()

    for field in [
        "incident_location",
        "city",
        "district",
    ]:
        normalized = normalize(
            getattr(fir, field, None)
        )

        if normalized:
            values.add(normalized)

    return values


# =========================================================
# 8. DATE AND TIME FEATURES
# =========================================================

def get_incident_date(fir):

    value = getattr(fir, "incident_date", None)

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    return None


def get_incident_time(fir):

    value = getattr(fir, "incident_time", None)

    if isinstance(value, time):
        return value

    return None


def calculate_date_similarity(fir_1, fir_2) -> float:

    date_1 = get_incident_date(fir_1)
    date_2 = get_incident_date(fir_2)

    if not date_1 or not date_2:
        return 0.0

    difference = abs(
        (date_1 - date_2).days
    )

    # Similarity gradually decreases as dates move apart.
    return round(
        math.exp(-difference / 30.0),
        6,
    )


def calculate_time_similarity(fir_1, fir_2) -> float:

    time_1 = get_incident_time(fir_1)
    time_2 = get_incident_time(fir_2)

    if not time_1 or not time_2:
        return 0.0

    seconds_1 = (
        time_1.hour * 3600
        + time_1.minute * 60
        + time_1.second
    )

    seconds_2 = (
        time_2.hour * 3600
        + time_2.minute * 60
        + time_2.second
    )

    difference = abs(seconds_1 - seconds_2)

    # Handle midnight boundary.
    difference = min(
        difference,
        86400 - difference,
    )

    return round(
        1.0 - (difference / 43200.0),
        6,
    )


# =========================================================
# 9. MAIN FEATURE EXTRACTION
# =========================================================

def extract_pair_features(
    fir_1,
    fir_2,
) -> dict[str, float]:

    features = {}

    # Person similarities
    features["persons_similarity"] = jaccard_similarity(
        extract_persons(fir_1),
        extract_persons(fir_2),
    )

    features["suspects_similarity"] = jaccard_similarity(
        extract_suspects(fir_1),
        extract_suspects(fir_2),
    )

    # Vehicle similarity
    features["vehicles_similarity"] = jaccard_similarity(
        extract_vehicles(fir_1),
        extract_vehicles(fir_2),
    )

    # Evidence similarity
    features["evidence_hash_similarity"] = jaccard_similarity(
        extract_evidence_hashes(fir_1),
        extract_evidence_hashes(fir_2),
    )

    features["evidence_title_similarity"] = jaccard_similarity(
        extract_evidence_titles(fir_1),
        extract_evidence_titles(fir_2),
    )

    # Location similarity
    features["location_similarity"] = jaccard_similarity(
        extract_locations(fir_1),
        extract_locations(fir_2),
    )

    features["city_match"] = exact_match(
        getattr(fir_1, "city", None),
        getattr(fir_2, "city", None),
    )

    features["district_match"] = exact_match(
        getattr(fir_1, "district", None),
        getattr(fir_2, "district", None),
    )

    # Modus operandi similarity
    features["modus_operandi_similarity"] = text_similarity(
        getattr(fir_1, "modus_operandi", None),
        getattr(fir_2, "modus_operandi", None),
    )

    # Crime category similarities
    features["incident_type_match"] = exact_match(
        getattr(fir_1, "incident_type", None),
        getattr(fir_2, "incident_type", None),
    )

    features["crime_category_match"] = exact_match(
        getattr(fir_1, "crime_category", None),
        getattr(fir_2, "crime_category", None),
    )

    # FIR description similarity
    features["description_similarity"] = text_similarity(
        getattr(fir_1, "description", None),
        getattr(fir_2, "description", None),
    )

    # Incident time and date
    features["incident_time_similarity"] = (
        calculate_time_similarity(fir_1, fir_2)
    )

    features["incident_date_similarity"] = (
        calculate_date_similarity(fir_1, fir_2)
    )

    # Missing information indicators
    available_fields = [
        "persons_similarity",
        "suspects_similarity",
        "vehicles_similarity",
        "evidence_hash_similarity",
        "evidence_title_similarity",
        "location_similarity",
        "modus_operandi_similarity",
        "incident_type_match",
        "crime_category_match",
        "description_similarity",
        "incident_time_similarity",
        "incident_date_similarity",
    ]

    missing_count = 0

    for field in available_fields:

        if field in {
            "persons_similarity",
            "suspects_similarity",
            "vehicles_similarity",
            "evidence_hash_similarity",
            "evidence_title_similarity",
            "location_similarity",
            "modus_operandi_similarity",
            "description_similarity",
        }:
            # For these fields, zero may mean either no match
            # or no information. Check the source fields.
            source_available = {
                "persons_similarity": (
                    bool(extract_persons(fir_1))
                    and bool(extract_persons(fir_2))
                ),
                "suspects_similarity": (
                    bool(extract_suspects(fir_1))
                    and bool(extract_suspects(fir_2))
                ),
                "vehicles_similarity": (
                    bool(extract_vehicles(fir_1))
                    and bool(extract_vehicles(fir_2))
                ),
                "evidence_hash_similarity": (
                    bool(extract_evidence_hashes(fir_1))
                    and bool(extract_evidence_hashes(fir_2))
                ),
                "evidence_title_similarity": (
                    bool(extract_evidence_titles(fir_1))
                    and bool(extract_evidence_titles(fir_2))
                ),
                "location_similarity": (
                    bool(extract_locations(fir_1))
                    and bool(extract_locations(fir_2))
                ),
                "modus_operandi_similarity": (
                    bool(tokenize(getattr(fir_1, "modus_operandi", None)))
                    and bool(tokenize(getattr(fir_2, "modus_operandi", None)))
                ),
                "description_similarity": (
                    bool(tokenize(getattr(fir_1, "description", None)))
                    and bool(tokenize(getattr(fir_2, "description", None)))
                ),
            }[field]

        elif field == "incident_time_similarity":
            source_available = (
                get_incident_time(fir_1) is not None
                and get_incident_time(fir_2) is not None
            )

        elif field == "incident_date_similarity":
            source_available = (
                get_incident_date(fir_1) is not None
                and get_incident_date(fir_2) is not None
            )

        else:
            source_available = True

        if not source_available:
            missing_count += 1

    features["missing_feature_count"] = float(missing_count)

    features["available_feature_ratio"] = round(
        (len(available_fields) - missing_count)
        / len(available_fields),
        6,
    )

    # Guarantee consistent feature order and numeric values.
    return {
        column: float(features.get(column, 0.0))
        for column in FEATURE_COLUMNS
    }
