
from __future__ import annotations

import argparse
import json
import math
import sys

from pathlib import Path
from typing import Any

import joblib
import pandas as pd


# =========================================================
# PROJECT PATH
# =========================================================

# File location:
# police-case-system/ai_ml/models/predict.py

PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# =========================================================
# FEATURE ENGINEERING IMPORTS
# =========================================================

from ai_ml.features import (
    MODEL_FEATURE_COLUMNS,
    ALL_FEATURE_COLUMNS,
    get_database_engine,
    fetch_one_fir_pair,
    build_pair_features,
    get_person_ids,
    get_vehicle_ids,
)


# =========================================================
# MODEL PATHS
# =========================================================

MODEL_DIR = (
    PROJECT_ROOT
    / "ai_ml"
    / "models"
    / "saved_models"
)

MODEL_PATH = MODEL_DIR / "best_model.joblib"

METADATA_PATH = MODEL_DIR / "model_metadata.json"

DEFAULT_THRESHOLD = 0.50


# =========================================================
# LOAD MODEL
# =========================================================

def load_model():

    if not MODEL_PATH.exists():

        raise FileNotFoundError(
            f"ML model not found: {MODEL_PATH}. "
            "Run the model training script first."
        )

    if not METADATA_PATH.exists():

        raise FileNotFoundError(
            f"Model metadata not found: {METADATA_PATH}"
        )

    # -----------------------------------------------------
    # LOAD METADATA
    # -----------------------------------------------------

    with open(
        METADATA_PATH,
        "r",
        encoding="utf-8",
    ) as file:

        metadata = json.load(file)

    if not isinstance(metadata, dict):

        raise RuntimeError(
            "Invalid model metadata format."
        )

    # -----------------------------------------------------
    # VALIDATE FEATURE COLUMNS
    # -----------------------------------------------------

    saved_features = metadata.get(
        "feature_columns"
    )

    if not saved_features:

        raise RuntimeError(
            "feature_columns missing from model metadata."
        )

    if saved_features != MODEL_FEATURE_COLUMNS:

        raise RuntimeError(
            "Model feature mismatch. "
            "The saved model and current features.py "
            "do not use the same feature columns. "
            "Retrain the model using the current features.py."
        )

    # -----------------------------------------------------
    # VALIDATE MODEL VERSION
    # -----------------------------------------------------

    model_version = metadata.get(
        "model_version"
    )

    if not model_version:

        raise RuntimeError(
            "model_version missing from model metadata."
        )

    # -----------------------------------------------------
    # LOAD TRAINED MODEL
    # -----------------------------------------------------

    model = joblib.load(
        MODEL_PATH
    )

    if not hasattr(model, "predict_proba"):

        raise RuntimeError(
            "Loaded model does not support predict_proba()."
        )

    if not hasattr(model, "classes_"):

        raise RuntimeError(
            "Loaded model does not expose classes_."
        )

    classes = list(model.classes_)

    if len(classes) != 2:

        raise RuntimeError(
            f"Expected a binary classification model. "
            f"Found classes: {classes}"
        )

    if not any(
        str(value).strip() == "1"
        or (
            isinstance(value, (int, float))
            and float(value) == 1.0
        )
        for value in classes
    ):

        raise RuntimeError(
            f"Positive class 1 not found in model classes: {classes}"
        )

    return model, metadata


# =========================================================
# POSITIVE CLASS INDEX
# =========================================================

def get_positive_class_index(model) -> int:

    """
    Find the probability column corresponding to class 1.

    Never assume that predict_proba()[0][1]
    automatically represents the positive class.
    """

    classes = list(model.classes_)

    for index, class_value in enumerate(classes):

        try:

            if float(class_value) == 1.0:

                return index

        except (TypeError, ValueError):

            continue

    raise RuntimeError(
        f"Positive class 1 not found in model classes: {classes}"
    )


# =========================================================
# DIRECT ENTITY LINKING
# =========================================================

def find_direct_entity_links(
    fir_a,
    fir_b,
    fir_persons,
    fir_vehicles,
):

    """
    Shared database references are explanation-only.

    They are not used as contextual ML model inputs.
    """

    _, suspects_a = get_person_ids(
        int(fir_a["id"]),
        fir_persons,
    )

    _, suspects_b = get_person_ids(
        int(fir_b["id"]),
        fir_persons,
    )

    vehicles_a = get_vehicle_ids(
        int(fir_a["id"]),
        fir_vehicles,
    )

    vehicles_b = get_vehicle_ids(
        int(fir_b["id"]),
        fir_vehicles,
    )

    common_suspect_ids = sorted(
        suspects_a & suspects_b
    )

    common_vehicle_ids = sorted(
        vehicles_a & vehicles_b
    )

    reasons = []

    if common_suspect_ids:

        reasons.append(
            "Shared SUSPECT/ACCUSED person database reference"
        )

    if common_vehicle_ids:

        reasons.append(
            "Shared vehicle database reference"
        )

    return {

        "direct_entity_match": bool(
            common_suspect_ids or common_vehicle_ids
        ),

        "matched_suspect_person_ids": common_suspect_ids,

        "matched_vehicle_ids": common_vehicle_ids,

        "match_reasons": reasons,
    }


# =========================================================
# FEATURE VALIDATION
# =========================================================

def validate_features(features: dict):

    if not isinstance(features, dict):

        raise TypeError(
            "Features must be provided as a dictionary."
        )

    # -----------------------------------------------------
    # CHECK MISSING FEATURES
    # -----------------------------------------------------

    missing_features = [

        column

        for column in ALL_FEATURE_COLUMNS

        if column not in features

    ]

    if missing_features:

        raise ValueError(
            "Missing features: "
            + ", ".join(missing_features)
        )

    # -----------------------------------------------------
    # VALIDATE MISSING FEATURE COUNT
    # -----------------------------------------------------

    try:

        missing_count = float(
            features["missing_feature_count"]
        )

    except (TypeError, ValueError):

        raise ValueError(
            "missing_feature_count must be numeric."
        )

    if not math.isfinite(missing_count):

        raise ValueError(
            "missing_feature_count must be finite."
        )

    if (
        not missing_count.is_integer()
        or not 0 <= missing_count <= 10
    ):

        raise ValueError(
            "missing_feature_count must be an integer "
            "between 0 and 10."
        )

    # -----------------------------------------------------
    # VALIDATE ALL OTHER FEATURES
    # -----------------------------------------------------

    for column in ALL_FEATURE_COLUMNS:

        if column == "missing_feature_count":
            continue

        try:

            value = float(
                features[column]
            )

        except (TypeError, ValueError):

            raise ValueError(
                f"Feature '{column}' must be numeric."
            )

        if not math.isfinite(value):

            raise ValueError(
                f"Feature '{column}' must be finite."
            )

        if not 0.0 <= value <= 1.0:

            raise ValueError(
                f"Invalid feature value for {column}: {value}"
            )


# =========================================================
# CONTEXTUAL ML PREDICTION
# =========================================================

def predict_pair_features(
    features: dict,
    threshold: float | None = None,
):

    # -----------------------------------------------------
    # LOAD MODEL
    # -----------------------------------------------------

    model, metadata = load_model()

    # -----------------------------------------------------
    # VALIDATE FEATURES
    # -----------------------------------------------------

    validate_features(features)

    # -----------------------------------------------------
    # BUILD MODEL INPUT
    # -----------------------------------------------------

    model_input = pd.DataFrame(

        [[

            float(features[column])

            for column in MODEL_FEATURE_COLUMNS

        ]],

        columns=MODEL_FEATURE_COLUMNS,

    )

    # -----------------------------------------------------
    # PREDICT PROBABILITY
    # -----------------------------------------------------

    probabilities = model.predict_proba(
        model_input
    )

    if len(probabilities) != 1:

        raise RuntimeError(
            "Expected exactly one prediction result."
        )

    positive_index = get_positive_class_index(
        model
    )

    probability = float(
        probabilities[0][positive_index]
    )

    if not math.isfinite(probability):

        raise RuntimeError(
            "Model returned a non-finite probability."
        )

    if not 0.0 <= probability <= 1.0:

        raise RuntimeError(
            f"Invalid model probability: {probability}"
        )

    # -----------------------------------------------------
    # THRESHOLD
    # -----------------------------------------------------

    if threshold is None:

        threshold = float(
            metadata.get(
                "threshold",
                DEFAULT_THRESHOLD,
            )
        )

    else:

        threshold = float(threshold)

    if (
        not math.isfinite(threshold)
        or not 0.0 <= threshold <= 1.0
    ):

        raise ValueError(
            "Threshold must be between 0 and 1."
        )

    # -----------------------------------------------------
    # ENTITY EXPLANATION
    # -----------------------------------------------------

    entity_explanation = {}

    for column in (

        "persons_similarity",

        "suspects_similarity",

        "vehicles_similarity",

    ):

        if column in features:

            entity_explanation[column] = float(
                features[column]
            )

    # -----------------------------------------------------
    # STATION EXPLANATION
    # -----------------------------------------------------

    station_explanation = None

    if "station_match" in features:

        station_explanation = float(
            features["station_match"]
        )

    # -----------------------------------------------------
    # PREDICTION RESULT
    # -----------------------------------------------------

    return {

        "ml_candidate_for_officer_review": (
            probability >= threshold
        ),

        "model_probability": round(
            probability,
            6,
        ),

        "threshold": float(threshold),

        "model_name": metadata.get(
            "model_name"
        ),

        "model_version": metadata.get(
            "model_version"
        ),

        "positive_class": 1,

        "model_classes": [
            str(value)
            for value in model.classes_
        ],

        "entity_similarity_explanation": (
            entity_explanation
        ),

        "excluded_context_explanation": {

            "station_match": station_explanation

        },

        "context_features_used": {

            column: float(features[column])

            for column in MODEL_FEATURE_COLUMNS

        },
    }


# =========================================================
# PREDICT USING FIR IDS
# =========================================================

def predict_pair(
    fir_id_a: int,
    fir_id_b: int,
    threshold: float | None = None,
):

    fir_id_a = int(fir_id_a)

    fir_id_b = int(fir_id_b)

    if fir_id_a == fir_id_b:

        raise ValueError(
            "Provide two different FIR IDs."
        )

    engine = get_database_engine()

    try:

        # -------------------------------------------------
        # FETCH FIR DATA
        # -------------------------------------------------

        (

            fir_a,

            fir_b,

            fir_persons,

            fir_vehicles,

        ) = fetch_one_fir_pair(

            engine,

            fir_id_a,

            fir_id_b,

        )

        # -------------------------------------------------
        # BUILD FEATURES
        # -------------------------------------------------

        features = build_pair_features(

            fir_a,

            fir_b,

            fir_persons,

            fir_vehicles,

        )

        # -------------------------------------------------
        # DIRECT ENTITY LINKING
        # -------------------------------------------------

        direct_result = find_direct_entity_links(

            fir_a,

            fir_b,

            fir_persons,

            fir_vehicles,

        )

        # -------------------------------------------------
        # CONTEXTUAL ML PREDICTION
        # -------------------------------------------------

        ml_result = predict_pair_features(

            features,

            threshold,

        )

        # -------------------------------------------------
        # CANDIDATE DECISION
        # -------------------------------------------------

        candidate_for_review = (

            direct_result["direct_entity_match"]

            or ml_result[
                "ml_candidate_for_officer_review"
            ]

        )

        # -------------------------------------------------
        # DECISION REASON
        # -------------------------------------------------

        if direct_result["direct_entity_match"]:

            decision_reason = (

                "A shared suspect/accused or vehicle database "

                "reference was found. Officer verification is required."

            )

        elif ml_result["ml_candidate_for_officer_review"]:

            decision_reason = (

                "The contextual ML score reached the configured "

                "review threshold. Officer verification is required."

            )

        else:

            decision_reason = (

                "No direct shared suspect/vehicle reference was found, "

                "and the contextual ML score did not reach the threshold."

            )

        # -------------------------------------------------
        # RETURN RESULT
        # -------------------------------------------------

        return {

            "fir_a": {

                "id": int(fir_a["id"]),

                "title": fir_a.get("title"),

                "station_id": fir_a.get("station_id"),

            },

            "fir_b": {

                "id": int(fir_b["id"]),

                "title": fir_b.get("title"),

                "station_id": fir_b.get("station_id"),

            },

            "candidate_for_officer_review": (
                candidate_for_review
            ),

            "decision_reason": decision_reason,

            "direct_entity_linking": direct_result,

            "contextual_ml": ml_result,

            "warning": (

                "A direct database reference or ML score is only an "

                "investigative lead. It does not establish real-world "

                "identity, guilt, or involvement. An authorized officer "

                "must verify the records and evidence."

            ),

        }

    finally:

        engine.dispose()


# =========================================================
# ORM COMPATIBILITY FUNCTION
# REQUIRED BY linking_service.py
# =========================================================

def predict_fir_pair(
    fir_1: Any,
    fir_2: Any,
) -> dict:

    if fir_1 is None or fir_2 is None:

        raise ValueError(
            "Both FIR objects are required."
        )

    fir_id_1 = int(fir_1.id)

    fir_id_2 = int(fir_2.id)

    result = predict_pair(

        fir_id_1,

        fir_id_2,

    )

    contextual_ml = result["contextual_ml"]

    probability = float(
        contextual_ml["model_probability"]
    )

    model_version = contextual_ml.get(
        "model_version"
    )

    if not model_version:

        raise RuntimeError(
            "Model version is missing from prediction result."
        )

    return {

        "ml_score": round(
            probability,
            4,
        ),

        "model_version": model_version,

        "model_name": contextual_ml.get(
            "model_name"
        ),

        "candidate_for_officer_review": result[
            "candidate_for_officer_review"
        ],

        "decision_reason": result[
            "decision_reason"
        ],

        "direct_entity_linking": result[
            "direct_entity_linking"
        ],

        "contextual_ml": contextual_ml,

        "warning": result["warning"],

    }


# =========================================================
# COMMAND LINE TEST
# =========================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(

        description=(
            "Police Case Intelligence ML Prediction"
        )

    )

    parser.add_argument(

        "--fir-a",

        type=int,

        required=True,

    )

    parser.add_argument(

        "--fir-b",

        type=int,

        required=True,

    )

    parser.add_argument(

        "--threshold",

        type=float,

        default=None,

    )

    args = parser.parse_args()

    result = predict_pair(

        args.fir_a,

        args.fir_b,

        args.threshold,

    )

    print(

        json.dumps(

            result,

            indent=4,

            ensure_ascii=False,

        )

    )
