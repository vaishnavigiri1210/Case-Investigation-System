
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy.orm import Session

from backend.app.models.fir import FIR
from backend.app.models.case_link import CaseLink

from ai_ml.models.predict import predict_fir_pair


logger = logging.getLogger(__name__)


# =========================================================
# CONFIGURATION
# =========================================================

WEIGHTS = {
    "persons": 0.30,
    "vehicles": 0.25,
    "evidence": 0.20,
    "locations": 0.15,
    "modus_operandi": 0.10,
}

HIGH_THRESHOLD = 0.70
MEDIUM_THRESHOLD = 0.40
MIN_AVAILABLE_WEIGHT = 0.40

MATH_SCORE_WEIGHT = 0.60
ML_SCORE_WEIGHT = 0.40


# =========================================================
# NORMALIZATION
# =========================================================

def normalize(value: Any) -> str:

    if value is None:
        return ""

    value = str(value).strip().lower()
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"[^\w\s]", "", value)

    return value.strip()


def normalize_set(values: list[Any]) -> set[str]:

    result = set()

    for value in values:

        normalized = normalize(value)

        if normalized:
            result.add(normalized)

    return result


# =========================================================
# JACCARD SIMILARITY
# =========================================================

def jaccard_similarity(
    set_1: set[str],
    set_2: set[str],
) -> float:

    if not set_1 and not set_2:
        return 0.0

    union = set_1.union(set_2)

    if not union:
        return 0.0

    intersection = set_1.intersection(set_2)

    return len(intersection) / len(union)


# =========================================================
# FIR ATTRIBUTE EXTRACTION
# =========================================================

def get_person_values(fir: FIR) -> set[str]:

    values = []

    for relation in getattr(fir, "fir_persons", None) or []:

        person = getattr(relation, "person", None)

        if not person:
            continue

        values.extend([
            getattr(person, "full_name", None),
            getattr(person, "alias_name", None),
        ])

    return normalize_set(values)


def get_vehicle_values(fir: FIR) -> set[str]:

    values = []

    for relation in getattr(fir, "fir_vehicles", None) or []:

        vehicle = getattr(relation, "vehicle", None)

        if not vehicle:
            continue

        values.append(
            getattr(vehicle, "registration_number", None)
        )

    return normalize_set(values)


def get_evidence_values(fir: FIR) -> set[str]:

    values = []

    for evidence in getattr(fir, "evidence_records", None) or []:

        file_hash = normalize(
            getattr(evidence, "file_hash", None)
        )

        evidence_title = normalize(
            getattr(evidence, "evidence_title", None)
        )

        if file_hash:
            values.append(f"hash:{file_hash}")

        if evidence_title:
            values.append(f"title:{evidence_title}")

    return set(values)


def get_location_values(fir: FIR) -> set[str]:

    values = [
        getattr(fir, "incident_location", None),
        getattr(fir, "city", None),
        getattr(fir, "district", None),
    ]

    return normalize_set(values)


def get_modus_values(fir: FIR) -> set[str]:

    value = getattr(fir, "modus_operandi", None)

    if not value:
        return set()

    return normalize_set(
        re.findall(r"\w+", str(value).lower())
    )


def get_fir_summary(fir: FIR) -> dict:

    return {
        "id": fir.id,
        "fir_number": getattr(fir, "fir_number", None),
        "station_id": fir.station_id,
    }


# =========================================================
# ATTRIBUTE COMPARISON
# =========================================================

def compare_attribute(
    name: str,
    values_1: set[str],
    values_2: set[str],
) -> dict:

    if not values_1 or not values_2:

        return {
            "name": name,
            "similarity": None,
            "matched": [],
            "different": [],
            "missing": [name],
            "available": False,
        }

    common = sorted(
        values_1.intersection(values_2)
    )

    different = sorted(
        values_1.symmetric_difference(values_2)
    )

    similarity = jaccard_similarity(
        values_1,
        values_2,
    )

    return {
        "name": name,
        "similarity": round(similarity, 4),
        "matched": common,
        "different": different,
        "missing": [],
        "available": True,
    }


# =========================================================
# LOAD FIR PAIR
# =========================================================

def get_fir_pair(
    db: Session,
    fir_id_1: int,
    fir_id_2: int,
):

    fir_1 = (
        db.query(FIR)
        .filter(FIR.id == fir_id_1)
        .first()
    )

    fir_2 = (
        db.query(FIR)
        .filter(FIR.id == fir_id_2)
        .first()
    )

    if not fir_1 or not fir_2:

        raise ValueError(
            "One or both FIR records were not found."
        )

    if fir_1.id == fir_2.id:

        raise ValueError(
            "An FIR cannot be compared with itself."
        )

    return fir_1, fir_2


# =========================================================
# FINAL REVIEW SCORE
# =========================================================

def calculate_final_review_score(
    math_score: float | None,
    ml_score: float | None,
) -> float | None:

    if math_score is None or ml_score is None:
        return None

    math_score = float(math_score)
    ml_score = float(ml_score)

    if not 0.0 <= math_score <= 1.0:
        raise ValueError("Invalid mathematical score.")

    if not 0.0 <= ml_score <= 1.0:
        raise ValueError("Invalid ML score.")

    final_score = (
        MATH_SCORE_WEIGHT * math_score
        + ML_SCORE_WEIGHT * ml_score
    )

    return round(final_score, 4)


# =========================================================
# MAIN MATHEMATICAL + ML COMPARISON
# =========================================================

def compare_firs(
    db: Session,
    fir_id_1: int,
    fir_id_2: int,
) -> dict:

    fir_1, fir_2 = get_fir_pair(
        db,
        fir_id_1,
        fir_id_2,
    )

    attribute_sets = {

        "persons": (
            get_person_values(fir_1),
            get_person_values(fir_2),
        ),

        "vehicles": (
            get_vehicle_values(fir_1),
            get_vehicle_values(fir_2),
        ),

        "evidence": (
            get_evidence_values(fir_1),
            get_evidence_values(fir_2),
        ),

        "locations": (
            get_location_values(fir_1),
            get_location_values(fir_2),
        ),

        "modus_operandi": (
            get_modus_values(fir_1),
            get_modus_values(fir_2),
        ),
    }

    attribute_scores = {}
    attribute_similarities = {}

    matched_attributes = {}
    different_attributes = {}
    missing_attributes = []

    weighted_total = 0.0
    available_weight = 0.0

    # -----------------------------------------------------
    # DISCRETE MATHEMATICS: WEIGHTED JACCARD
    # -----------------------------------------------------

    for name, (values_1, values_2) in attribute_sets.items():

        result = compare_attribute(
            name,
            values_1,
            values_2,
        )

        attribute_scores[name] = result

        attribute_similarities[name] = (
            result["similarity"]
        )

        if result["available"]:

            weight = WEIGHTS[name]

            weighted_total += (
                result["similarity"] * weight
            )

            available_weight += weight

            matched_attributes[name] = (
                result["matched"]
            )

            different_attributes[name] = (
                result["different"]
            )

        else:

            missing_attributes.append(name)

    # -----------------------------------------------------
    # MATHEMATICAL SCORE
    # -----------------------------------------------------

    if available_weight < MIN_AVAILABLE_WEIGHT:

        math_score = None
        recommendation = "INSUFFICIENT_DATA"

    else:

        math_score = round(
            weighted_total / available_weight,
            4,
        )

        if math_score >= HIGH_THRESHOLD:

            recommendation = "HIGH_PRIORITY_REVIEW"

        elif math_score >= MEDIUM_THRESHOLD:

            recommendation = "MANUAL_REVIEW"

        else:

            recommendation = "LOW_PRIORITY_REVIEW"

    # -----------------------------------------------------
    # MACHINE LEARNING PREDICTION
    # -----------------------------------------------------

    ml_result = None
    ml_error = None

    ml_score = None
    ml_model_version = None
    ml_model_name = None

    final_review_score = None

    try:

        ml_result = predict_fir_pair(
            fir_1,
            fir_2,
        )

        if not isinstance(ml_result, dict):

            raise TypeError(
                "ML prediction must return a dictionary."
            )

        if ml_result.get("ml_score") is None:

            raise ValueError(
                "ML model returned an empty probability."
            )

        ml_score = float(
            ml_result["ml_score"]
        )

        if not 0.0 <= ml_score <= 1.0:

            raise ValueError(
                f"Invalid ML probability: {ml_score}"
            )

        ml_model_version = ml_result.get(
            "model_version"
        )

        ml_model_name = ml_result.get(
            "model_name"
        )

        if not ml_model_version:

            raise ValueError(
                "ML model version is missing."
            )

        # -------------------------------------------------
        # FINAL REVIEW SCORE
        # -------------------------------------------------

        final_review_score = calculate_final_review_score(
            math_score,
            ml_score,
        )

    except Exception as exc:

        ml_score = None
        ml_model_version = None
        ml_model_name = None
        final_review_score = None

        ml_error = (
            f"{type(exc).__name__}: {str(exc)}"
        )

        logger.exception(
            "ML prediction failed for FIR pair %s and %s",
            fir_1.id,
            fir_2.id,
        )

    # -----------------------------------------------------
    # EXPLANATION
    # -----------------------------------------------------

    explanation = {

        "method": "Weighted Jaccard Similarity",

        "weights": WEIGHTS,

        "available_weight": round(
            available_weight,
            4,
        ),

        "missing_information_is_not_treated_as_mismatch": True,

        "mathematical_recommendation": recommendation,

        "ml_prediction": ml_result,

        "ml_error": ml_error,

        "ml_model_name": ml_model_name,

        "ml_model_version": ml_model_version,

        "score_formula": (
            "0.60 * math_score + 0.40 * ml_score"
        ),

        "final_review_score": final_review_score,

        "human_review_required": True,

        "notice": (
            "Similarity and ML scores are experimental investigative "
            "leads. They do not establish guilt, criminal intent, "
            "or a confirmed relationship between FIRs. "
            "Authorized officer verification is required."
        ),
    }

    # -----------------------------------------------------
    # RETURN COMPARISON
    # -----------------------------------------------------

    return {

        "fir_1": get_fir_summary(fir_1),

        "fir_2": get_fir_summary(fir_2),

        "attribute_similarities": attribute_similarities,

        "attribute_scores": attribute_scores,

        "math_score": math_score,

        "available_weight": round(
            available_weight,
            4,
        ),

        "matched_attributes": matched_attributes,

        "different_attributes": different_attributes,

        "missing_attributes": missing_attributes,

        "recommendation": recommendation,

        "triggered_rules": [recommendation],

        "explanation": explanation,

        "ml_score": ml_score,

        "ml_model_version": ml_model_version,

        "ml_model_name": ml_model_name,

        "final_review_score": final_review_score,

        "ml_prediction": ml_result,

        "ml_error": ml_error,

        "requires_human_review": True,
    }


# =========================================================
# CANDIDATE GENERATION
# =========================================================

def generate_candidate_links(
    db: Session,
    fir_id: int,
    current_user,
) -> list[CaseLink]:

    source_fir = (
        db.query(FIR)
        .filter(FIR.id == fir_id)
        .first()
    )

    if not source_fir:

        raise ValueError(
            "Source FIR not found."
        )

    role = getattr(
        current_user.role,
        "value",
        current_user.role,
    )

    if role != "ADMIN":

        if (
            current_user.station_id is None
            or current_user.station_id != source_fir.station_id
        ):

            raise PermissionError(
                "You can generate candidates only for your own station FIR."
            )

    # -----------------------------------------------------
    # GET CROSS-STATION FIR RECORDS
    # -----------------------------------------------------

    candidate_firs = (
        db.query(FIR)
        .filter(
            FIR.id != source_fir.id,
            FIR.station_id != source_fir.station_id,
        )
        .order_by(FIR.id.asc())
        .all()
    )

    created_links = []

    try:

        for candidate_fir in candidate_firs:

            first_id = min(
                source_fir.id,
                candidate_fir.id,
            )

            second_id = max(
                source_fir.id,
                candidate_fir.id,
            )

            # -------------------------------------------------
            # CHECK EXISTING LINK
            # -------------------------------------------------

            existing = (
                db.query(CaseLink)
                .filter(
                    CaseLink.fir_id_1 == first_id,
                    CaseLink.fir_id_2 == second_id,
                )
                .first()
            )

            if existing:
                continue

            # -------------------------------------------------
            # MATH + ML COMPARISON
            # -------------------------------------------------

            comparison = compare_firs(
                db,
                source_fir.id,
                candidate_fir.id,
            )

            math_score = comparison["math_score"]

            ml_score = comparison["ml_score"]

            final_review_score = comparison[
                "final_review_score"
            ]

            # -------------------------------------------------
            # REQUIRE VALID ML PREDICTION
            # -------------------------------------------------

            if ml_score is None:

                raise RuntimeError(
                    "ML prediction failed for FIR pair "
                    f"{first_id} and {second_id}. "
                    "Candidate generation stopped to prevent "
                    "saving incomplete ML scores. "
                    f"Reason: {comparison['ml_error']}"
                )

            if final_review_score is None:

                raise RuntimeError(
                    "Final review score could not be calculated "
                    f"for FIR pair {first_id} and {second_id}."
                )

            # -------------------------------------------------
            # PRESERVE ORIGINAL MATH CANDIDATE RULE
            # -------------------------------------------------

            if math_score is None:
                continue

            if comparison["recommendation"] not in {

                "HIGH_PRIORITY_REVIEW",

                "MANUAL_REVIEW",

            }:

                continue

            # -------------------------------------------------
            # SERIALIZE EXPLANATION
            # -------------------------------------------------

            explanation_text = json.dumps(
                comparison["explanation"],
                ensure_ascii=False,
                default=str,
            )

            # -------------------------------------------------
            # CREATE CASE LINK
            # -------------------------------------------------

            link = CaseLink(

                fir_id_1=first_id,

                fir_id_2=second_id,

                math_score=math_score,

                ml_score=ml_score,

                final_review_score=final_review_score,

                matched_attributes=comparison[
                    "matched_attributes"
                ],

                different_attributes=comparison[
                    "different_attributes"
                ],

                missing_attributes=comparison[
                    "missing_attributes"
                ],

                explanation=explanation_text,

                ml_model_version=comparison[
                    "ml_model_version"
                ],

                review_status="PENDING",
            )

            db.add(link)

            created_links.append(link)

        # -----------------------------------------------------
        # COMMIT
        # -----------------------------------------------------

        if created_links:

            db.commit()

            for link in created_links:

                db.refresh(link)

        return created_links

    except Exception:

        db.rollback()

        logger.exception(
            "Candidate link generation failed for FIR ID %s",
            fir_id,
        )

        raise
