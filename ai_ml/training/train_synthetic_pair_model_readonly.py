"""
READ-ONLY Synthetic Police Case Pair ML Training and Validation.

Input:
    ai_ml/dataset/ground_truth_pairs.csv

New outputs only:
    ai_ml/models/readonly_training_run/
        case_pair_model_readonly.joblib
        case_pair_model_readonly_metadata.json
        ml_training_report_readonly.json
        heldout_predictions_readonly.csv

IMPORTANT:
- Does NOT modify ground_truth_pairs.csv.
- Does NOT modify any MySQL table.
- Does NOT connect to MySQL.
- Does NOT overwrite the existing saved_models directory.
- Does NOT run the synthetic dataset generator.
- Uses scenario-wise splitting to prevent scenario leakage.
"""

from __future__ import annotations

import csv
import json
import math
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn

from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


# ============================================================
# 1. PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = (
    PROJECT_ROOT
    / "ai_ml"
    / "dataset"
    / "ground_truth_pairs.csv"
)

# New output directory. Existing model files are untouched.
OUTPUT_DIR = (
    PROJECT_ROOT
    / "ai_ml"
    / "models"
    / "readonly_training_run"
)

MODEL_PATH = OUTPUT_DIR / "case_pair_model_readonly.joblib"
METADATA_PATH = OUTPUT_DIR / "case_pair_model_readonly_metadata.json"
REPORT_PATH = OUTPUT_DIR / "ml_training_report_readonly.json"
PREDICTIONS_PATH = OUTPUT_DIR / "heldout_predictions_readonly.csv"


# ============================================================
# 2. CONFIGURATION
# ============================================================

SEED = 20261121

EXPECTED_TOTAL_PAIRS = 2000

EXPECTED_LABEL_COUNTS = {
    "STRONG": 400,
    "PARTIAL": 600,
    "NON_MATCH": 1000,
}

EXPECTED_SCENARIO_GROUPS = 100

TEST_GROUP_RATIO = 0.25

LABEL_ORDER = [
    "STRONG",
    "PARTIAL",
    "NON_MATCH",
]

LINK_LABELS = {
    "STRONG",
    "PARTIAL",
}

FEATURE_COLUMNS = [
    "identity_match",
    "identity_conflict",
    "identity_missing",
    "vehicle_entity_match",
    "vehicle_registration_match",
    "vehicle_color_conflict",
    "evidence_hash_match",
    "modus_operandi_similarity",
    "category_match",
    "location_similarity",
    "name_similarity",
    "age_conflict",
    "time_similarity",
    "missing_attribute_count",
]

REQUIRED_COLUMNS = [
    "fir_id_1",
    "fir_id_2",
    "ground_truth_label",
    "scenario_id",
    "scenario_type",
    "split",
] + FEATURE_COLUMNS


# ============================================================
# 3. GENERAL HELPERS
# ============================================================

def print_heading(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def stop_with_error(message: str) -> None:
    print("\n[ERROR]", message)
    sys.exit(1)


def json_safe(value: Any) -> Any:
    """Convert NumPy/Pandas values into JSON-compatible Python values."""

    if isinstance(value, dict):
        return {
            str(key): json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]

    if isinstance(value, np.ndarray):
        return value.tolist()

    if isinstance(value, (np.integer,)):
        return int(value)

    if isinstance(value, (np.floating,)):
        return float(value)

    if isinstance(value, (np.bool_,)):
        return bool(value)

    if pd.isna(value):
        return None

    return value


# ============================================================
# 4. READ DATASET
# ============================================================

def load_dataset() -> pd.DataFrame:
    print_heading("STEP 1 - READ SYNTHETIC DATASET")

    if not DATASET_PATH.exists():
        stop_with_error(
            f"Dataset file not found:\n{DATASET_PATH}"
        )

    print("[INFO] Reading dataset:")
    print(DATASET_PATH)

    try:
        df = pd.read_csv(
            DATASET_PATH,
            dtype={
                "fir_id_1": str,
                "fir_id_2": str,
                "scenario_id": str,
                "ground_truth_label": str,
                "scenario_type": str,
                "split": str,
            },
        )
    except Exception as exc:
        stop_with_error(f"Could not read CSV: {exc}")

    print(f"[INFO] Rows loaded: {len(df)}")
    print(f"[INFO] Columns found: {len(df.columns)}")

    return df


# ============================================================
# 5. DATASET VALIDATION
# ============================================================

def validate_dataset(df: pd.DataFrame) -> dict[str, Any]:
    print_heading("STEP 2 - READ-ONLY DATASET VALIDATION")

    validation_results: dict[str, Any] = {
        "dataset_path": str(DATASET_PATH),
        "total_rows": int(len(df)),
        "validation_passed": False,
        "checks": {},
    }

    # --------------------------------------------------------
    # 5.1 Required columns
    # --------------------------------------------------------

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:
        stop_with_error(
            "Required columns missing:\n"
            + "\n".join(missing_columns)
        )

    print("[PASS] All required columns are present.")

    validation_results["checks"]["required_columns"] = True

    # --------------------------------------------------------
    # 5.2 Total row count
    # --------------------------------------------------------

    if len(df) != EXPECTED_TOTAL_PAIRS:
        stop_with_error(
            f"Expected {EXPECTED_TOTAL_PAIRS} pairs, "
            f"but found {len(df)}."
        )

    print(f"[PASS] Total pair count: {len(df)}")

    validation_results["checks"]["total_pair_count"] = True

    # --------------------------------------------------------
    # 5.3 Required text fields
    # --------------------------------------------------------

    text_columns = [
        "fir_id_1",
        "fir_id_2",
        "ground_truth_label",
        "scenario_id",
        "scenario_type",
    ]

    for column in text_columns:
        if df[column].isna().any():
            stop_with_error(
                f"Null values found in required column: {column}"
            )

        if df[column].astype(str).str.strip().eq("").any():
            stop_with_error(
                f"Empty values found in required column: {column}"
            )

    print("[PASS] Required text fields contain no empty values.")

    validation_results["checks"]["required_text_fields"] = True

    # --------------------------------------------------------
    # 5.4 Label validation
    # --------------------------------------------------------

    df["ground_truth_label"] = (
        df["ground_truth_label"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    found_labels = set(df["ground_truth_label"].unique())
    expected_labels = set(LABEL_ORDER)

    if found_labels != expected_labels:
        stop_with_error(
            f"Unexpected labels found.\n"
            f"Expected: {sorted(expected_labels)}\n"
            f"Found: {sorted(found_labels)}"
        )

    label_counts = Counter(df["ground_truth_label"])

    print("\n[INFO] Label distribution:")

    for label in LABEL_ORDER:
        count = int(label_counts[label])
        expected = EXPECTED_LABEL_COUNTS[label]

        print(f"  {label:12} : {count}")

        if count != expected:
            stop_with_error(
                f"Unexpected {label} count. "
                f"Expected {expected}, found {count}."
            )

    print("[PASS] Label distribution matches the expected dataset.")

    validation_results["label_distribution"] = dict(label_counts)
    validation_results["checks"]["label_distribution"] = True

    # --------------------------------------------------------
    # 5.5 Scenario group validation
    # --------------------------------------------------------

    scenario_counts = df.groupby("scenario_id").size()

    if len(scenario_counts) != EXPECTED_SCENARIO_GROUPS:
        stop_with_error(
            f"Expected {EXPECTED_SCENARIO_GROUPS} scenario groups, "
            f"found {len(scenario_counts)}."
        )

    incorrect_group_sizes = scenario_counts[
        scenario_counts != 20
    ]

    if not incorrect_group_sizes.empty:
        stop_with_error(
            "Some scenario groups do not contain exactly 20 pairs:\n"
            f"{incorrect_group_sizes.to_dict()}"
        )

    print(
        f"[PASS] Scenario groups: {len(scenario_counts)} "
        "(20 pairs per group)."
    )

    validation_results["scenario_group_count"] = int(
        len(scenario_counts)
    )

    validation_results["checks"]["scenario_group_structure"] = True

    # --------------------------------------------------------
    # 5.6 Every scenario must have one label
    # --------------------------------------------------------

    labels_per_scenario = (
        df.groupby("scenario_id")["ground_truth_label"]
        .nunique()
    )

    inconsistent_scenarios = labels_per_scenario[
        labels_per_scenario != 1
    ]

    if not inconsistent_scenarios.empty:
        stop_with_error(
            "A scenario contains multiple ground-truth labels:\n"
            f"{inconsistent_scenarios.to_dict()}"
        )

    print("[PASS] Each scenario group has exactly one label.")

    validation_results["checks"]["scenario_label_consistency"] = True

    # --------------------------------------------------------
    # 5.7 Scenario type consistency
    # --------------------------------------------------------

    scenario_type_counts = (
        df.groupby("scenario_id")["scenario_type"]
        .nunique()
    )

    inconsistent_types = scenario_type_counts[
        scenario_type_counts != 1
    ]

    if not inconsistent_types.empty:
        stop_with_error(
            "A scenario contains multiple scenario_type values:\n"
            f"{inconsistent_types.to_dict()}"
        )

    print("[PASS] Each scenario group has one scenario_type value.")

    validation_results["checks"]["scenario_type_consistency"] = True

    # --------------------------------------------------------
    # 5.8 Unique FIR pair validation
    # --------------------------------------------------------

    df["fir_id_1"] = df["fir_id_1"].astype(str).str.strip()
    df["fir_id_2"] = df["fir_id_2"].astype(str).str.strip()

    invalid_pairs = df[
        df["fir_id_1"] == df["fir_id_2"]
    ]

    if not invalid_pairs.empty:
        stop_with_error(
            "Found pairs where fir_id_1 and fir_id_2 are identical."
        )

    pair_keys = df.apply(
        lambda row: tuple(
            sorted([row["fir_id_1"], row["fir_id_2"]])
        ),
        axis=1,
    )

    if pair_keys.duplicated().any():
        duplicate_count = int(pair_keys.duplicated().sum())

        stop_with_error(
            f"Found {duplicate_count} duplicate FIR pairs."
        )

    print("[PASS] All FIR pair combinations are unique.")

    validation_results["checks"]["unique_fir_pairs"] = True

    # --------------------------------------------------------
    # 5.9 Feature validation
    # --------------------------------------------------------

    feature_df = df[FEATURE_COLUMNS].copy()

    for column in FEATURE_COLUMNS:
        feature_df[column] = pd.to_numeric(
            feature_df[column],
            errors="coerce",
        )

    if feature_df.isna().any().any():
        bad_columns = (
            feature_df.columns[
                feature_df.isna().any()
            ].tolist()
        )

        stop_with_error(
            "Missing or non-numeric feature values found in:\n"
            + ", ".join(bad_columns)
        )

    feature_array = feature_df.to_numpy(dtype=float)

    if not np.isfinite(feature_array).all():
        stop_with_error(
            "Infinite or non-finite feature values found."
        )

    print(
        f"[PASS] All {len(FEATURE_COLUMNS)} feature columns "
        "contain finite numeric values."
    )

    validation_results["checks"]["numeric_features"] = True

    # --------------------------------------------------------
    # 5.10 Original split column check
    # --------------------------------------------------------

    # The existing split column is read only.
    # This script creates its own split in memory.

    existing_split_values = (
        df["split"]
        .fillna("")
        .astype(str)
        .str.strip()
        .value_counts()
        .to_dict()
    )

    print("\n[INFO] Existing split column values:")
    print(existing_split_values)

    print(
        "[INFO] Existing split column will NOT be changed "
        "or used for model splitting."
    )

    validation_results["existing_split_distribution"] = (
        existing_split_values
    )

    validation_results["checks"]["existing_split_read_only"] = True

    # --------------------------------------------------------
    # 5.11 Final validation
    # --------------------------------------------------------

    validation_results["validation_passed"] = True

    print("\n[PASS] ALL PRE-TRAINING VALIDATION CHECKS PASSED.")

    return validation_results


# ============================================================
# 6. SCENARIO-WISE TRAIN / TEST SPLIT
# ============================================================

def create_scenario_split(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:

    print_heading("STEP 3 - SCENARIO-WISE TRAIN / TEST SPLIT")

    rng = random.Random(SEED)

    train_scenarios: set[str] = set()
    test_scenarios: set[str] = set()

    scenario_labels = (
        df.groupby("scenario_id")["ground_truth_label"]
        .first()
    )

    for label in LABEL_ORDER:
        groups = [
            str(scenario_id)
            for scenario_id, group_label in scenario_labels.items()
            if group_label == label
        ]

        groups.sort()
        rng.shuffle(groups)

        test_count = max(
            1,
            round(len(groups) * TEST_GROUP_RATIO),
        )

        label_test_groups = set(groups[:test_count])
        label_train_groups = set(groups[test_count:])

        test_scenarios.update(label_test_groups)
        train_scenarios.update(label_train_groups)

        print(
            f"{label:12} | "
            f"Total groups: {len(groups):2} | "
            f"Train groups: {len(label_train_groups):2} | "
            f"Test groups: {len(label_test_groups):2}"
        )

    # Check no scenario group appears in both sets.
    overlap = train_scenarios.intersection(test_scenarios)

    if overlap:
        stop_with_error(
            f"Scenario leakage detected: {sorted(overlap)}"
        )

    train_df = df[
        df["scenario_id"].astype(str).isin(train_scenarios)
    ].copy()

    test_df = df[
        df["scenario_id"].astype(str).isin(test_scenarios)
    ].copy()

    if train_df.empty or test_df.empty:
        stop_with_error("Train or test dataset is empty.")

    train_labels = set(train_df["ground_truth_label"].unique())
    test_labels = set(test_df["ground_truth_label"].unique())

    if train_labels != set(LABEL_ORDER):
        stop_with_error(
            f"Training data does not contain all labels: {train_labels}"
        )

    if test_labels != set(LABEL_ORDER):
        stop_with_error(
            f"Test data does not contain all labels: {test_labels}"
        )

    print("\n[INFO] Pair-level split:")
    print(f"  Training pairs: {len(train_df)}")
    print(f"  Testing pairs : {len(test_df)}")

    print("\n[INFO] Training label distribution:")
    print(train_df["ground_truth_label"].value_counts().to_dict())

    print("\n[INFO] Testing label distribution:")
    print(test_df["ground_truth_label"].value_counts().to_dict())

    print("\n[PASS] No scenario group leakage detected.")

    split_info = {
        "random_seed": SEED,
        "split_method": "scenario_group_based",
        "test_group_ratio": TEST_GROUP_RATIO,
        "train_scenario_count": len(train_scenarios),
        "test_scenario_count": len(test_scenarios),
        "train_pair_count": len(train_df),
        "test_pair_count": len(test_df),
        "scenario_overlap_count": len(overlap),
        "train_scenarios": sorted(train_scenarios),
        "test_scenarios": sorted(test_scenarios),
    }

    return train_df, test_df, split_info


# ============================================================
# 7. MODEL DEFINITIONS
# ============================================================

def create_models() -> dict[str, Any]:

    logistic_model = Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    max_iter=3000,
                    class_weight="balanced",
                    random_state=SEED,
                ),
            ),
        ]
    )

    random_forest_model = RandomForestClassifier(
        n_estimators=300,
        max_depth=8,
        min_samples_leaf=3,
        class_weight="balanced_subsample",
        random_state=SEED,
        n_jobs=-1,
    )

    return {
        "Logistic Regression": logistic_model,
        "Random Forest": random_forest_model,
    }


# ============================================================
# 8. MODEL EVALUATION
# ============================================================

def evaluate_model(
    model: Any,
    X_test: pd.DataFrame,
    y_test: pd.Series,
) -> dict[str, Any]:

    predictions = model.predict(X_test)

    predicted_classes = list(model.classes_)

    probabilities = model.predict_proba(X_test)

    # --------------------------------------------------------
    # Multiclass metrics
    # --------------------------------------------------------

    multiclass_accuracy = accuracy_score(
        y_test,
        predictions,
    )

    multiclass_macro_f1 = f1_score(
        y_test,
        predictions,
        labels=LABEL_ORDER,
        average="macro",
        zero_division=0,
    )

    multiclass_matrix = confusion_matrix(
        y_test,
        predictions,
        labels=LABEL_ORDER,
    )

    # --------------------------------------------------------
    # Binary link / non-link metrics
    # STRONG + PARTIAL = LINK
    # NON_MATCH = NON_LINK
    # --------------------------------------------------------

    y_test_binary = y_test.isin(LINK_LABELS).astype(int)

    predicted_binary = pd.Series(
        predictions,
        index=y_test.index,
    ).isin(LINK_LABELS).astype(int)

    binary_accuracy = accuracy_score(
        y_test_binary,
        predicted_binary,
    )

    binary_precision = precision_score(
        y_test_binary,
        predicted_binary,
        zero_division=0,
    )

    binary_recall = recall_score(
        y_test_binary,
        predicted_binary,
        zero_division=0,
    )

    binary_f1 = f1_score(
        y_test_binary,
        predicted_binary,
        zero_division=0,
    )

    binary_matrix = confusion_matrix(
        y_test_binary,
        predicted_binary,
        labels=[0, 1],
    )

    tn, fp, fn, tp = binary_matrix.ravel()

    false_positive_rate = (
        float(fp / (fp + tn))
        if (fp + tn) > 0
        else 0.0
    )

    # --------------------------------------------------------
    # Binary link probability for ROC-AUC
    # --------------------------------------------------------

    class_to_index = {
        label: index
        for index, label in enumerate(predicted_classes)
    }

    link_probability = np.zeros(len(X_test), dtype=float)

    for link_label in LINK_LABELS:
        if link_label in class_to_index:
            link_probability += probabilities[
                :,
                class_to_index[link_label],
            ]

    try:
        binary_roc_auc = roc_auc_score(
            y_test_binary,
            link_probability,
        )
    except ValueError:
        binary_roc_auc = None

    return {
        "binary": {
            "accuracy": float(binary_accuracy),
            "precision": float(binary_precision),
            "recall": float(binary_recall),
            "f1_score": float(binary_f1),
            "roc_auc": (
                float(binary_roc_auc)
                if binary_roc_auc is not None
                else None
            ),
            "false_positive_rate": float(false_positive_rate),
            "confusion_matrix": binary_matrix.tolist(),
            "confusion_matrix_labels": [
                "NON_LINK",
                "LINK",
            ],
            "true_negative": int(tn),
            "false_positive": int(fp),
            "false_negative": int(fn),
            "true_positive": int(tp),
        },
        "multiclass": {
            "accuracy": float(multiclass_accuracy),
            "macro_f1": float(multiclass_macro_f1),
            "confusion_matrix": multiclass_matrix.tolist(),
            "class_order": LABEL_ORDER,
        },
        "predictions": [str(item) for item in predictions],
        "link_probabilities": link_probability.tolist(),
    }


# ============================================================
# 9. TRAIN AND COMPARE MODELS
# ============================================================

def train_and_compare(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> tuple[Any, str, dict[str, Any], dict[str, Any]]:

    print_heading("STEP 4 - TRAIN AND COMPARE ML MODELS")

    X_train = train_df[FEATURE_COLUMNS].astype(float)
    y_train = train_df["ground_truth_label"].astype(str)

    X_test = test_df[FEATURE_COLUMNS].astype(float)
    y_test = test_df["ground_truth_label"].astype(str)

    models = create_models()

    results: dict[str, Any] = {}
    fitted_models: dict[str, Any] = {}

    for model_name, model in models.items():

        print_heading(f"TRAINING: {model_name}")

        model.fit(X_train, y_train)

        metrics = evaluate_model(
            model,
            X_test,
            y_test,
        )

        fitted_models[model_name] = model

        results[model_name] = {
            "binary": metrics["binary"],
            "multiclass": metrics["multiclass"],
        }

        print("\nBinary link detection metrics:")
        print(
            f"  Accuracy           : "
            f"{metrics['binary']['accuracy']:.4f}"
        )
        print(
            f"  Precision          : "
            f"{metrics['binary']['precision']:.4f}"
        )
        print(
            f"  Recall             : "
            f"{metrics['binary']['recall']:.4f}"
        )
        print(
            f"  F1 Score           : "
            f"{metrics['binary']['f1_score']:.4f}"
        )

        roc_value = metrics["binary"]["roc_auc"]

        print(
            f"  ROC-AUC            : "
            f"{roc_value:.4f}"
            if roc_value is not None
            else "  ROC-AUC            : Not available"
        )

        print(
            f"  False Positive Rate: "
            f"{metrics['binary']['false_positive_rate']:.4f}"
        )

        print("\nMulticlass metrics:")
        print(
            f"  Accuracy           : "
            f"{metrics['multiclass']['accuracy']:.4f}"
        )
        print(
            f"  Macro F1           : "
            f"{metrics['multiclass']['macro_f1']:.4f}"
        )

        print("\nBinary Confusion Matrix:")
        print("Labels: NON_LINK, LINK")
        print(metrics["binary"]["confusion_matrix"])

        print("\nMulticlass Confusion Matrix:")
        print("Labels: STRONG, PARTIAL, NON_MATCH")
        print(metrics["multiclass"]["confusion_matrix"])

    # --------------------------------------------------------
    # Model selection
    # Primary: Binary F1
    # Secondary: Binary accuracy
    # --------------------------------------------------------

    selected_name = max(
        results.keys(),
        key=lambda name: (
            results[name]["binary"]["f1_score"],
            results[name]["binary"]["accuracy"],
        ),
    )

    selected_evaluation_model = fitted_models[selected_name]

    selected_metrics = evaluate_model(
        selected_evaluation_model,
        X_test,
        y_test,
    )

    print_heading("MODEL COMPARISON RESULT")

    print("Selection priority:")
    print("1. Binary link-detection F1 Score")
    print("2. Binary link-detection Accuracy")

    print(f"\nSelected model: {selected_name}")

    print(
        "Held-out binary F1: "
        f"{selected_metrics['binary']['f1_score']:.4f}"
    )

    print(
        "Held-out binary Accuracy: "
        f"{selected_metrics['binary']['accuracy']:.4f}"
    )

    return (
        selected_evaluation_model,
        selected_name,
        results,
        selected_metrics,
    )


# ============================================================
# 10. REFIT SELECTED MODEL ON ALL LABELED DATA
# ============================================================

def refit_selected_model(
    selected_name: str,
    df: pd.DataFrame,
) -> Any:

    print_heading("STEP 5 - FINAL MODEL REFIT")

    print(
        "[INFO] Evaluation metrics above come from the "
        "held-out scenario test set."
    )

    print(
        "[INFO] Now refitting the selected model on all "
        "labeled pairs for the saved research artifact."
    )

    all_X = df[FEATURE_COLUMNS].astype(float)
    all_y = df["ground_truth_label"].astype(str)

    models = create_models()
    final_model = models[selected_name]

    final_model.fit(all_X, all_y)

    print("[PASS] Final model refit completed.")

    return final_model


# ============================================================
# 11. SAVE HELD-OUT PREDICTIONS
# ============================================================

def save_heldout_predictions(
    model: Any,
    test_df: pd.DataFrame,
) -> None:

    print_heading("STEP 6 - SAVE HELD-OUT PREDICTIONS")

    # Create output directory before saving files.
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    X_test = test_df[FEATURE_COLUMNS].astype(float)
    predictions = model.predict(X_test)
    probabilities = model.predict_proba(X_test)

    class_names = list(model.classes_)

    class_to_index = {
        label: index
        for index, label in enumerate(class_names)
    }

    link_probability = np.zeros(
        len(test_df),
        dtype=float,
    )

    for label in LINK_LABELS:
        if label in class_to_index:
            link_probability += probabilities[
                :,
                class_to_index[label],
            ]

    output_df = test_df[
        [
            "fir_id_1",
            "fir_id_2",
            "scenario_id",
            "scenario_type",
            "ground_truth_label",
        ]
    ].copy()

    output_df["predicted_label"] = predictions
    output_df["link_probability"] = link_probability

    for index, label in enumerate(class_names):
        safe_name = (
            str(label)
            .lower()
            .replace("-", "_")
        )

        output_df[
            f"probability_{safe_name}"
        ] = probabilities[:, index]

    output_df["prediction_correct"] = (
        output_df["ground_truth_label"]
        == output_df["predicted_label"]
    )

    output_df.to_csv(
        PREDICTIONS_PATH,
        index=False,
        quoting=csv.QUOTE_MINIMAL,
    )

    print("[PASS] Held-out predictions saved:")
    print(PREDICTIONS_PATH)

    print(
        "[INFO] This is a new output file. "
        "The original ground_truth_pairs.csv is untouched."
    )


# ============================================================
# 12. SAVE MODEL AND METADATA
# ============================================================

def save_model_and_metadata(
    final_model: Any,
    selected_name: str,
    validation_results: dict[str, Any],
    split_info: dict[str, Any],
    model_results: dict[str, Any],
) -> None:

    print_heading("STEP 7 - SAVE NEW MODEL ARTIFACT")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    joblib.dump(
        final_model,
        MODEL_PATH,
    )

    metadata = {
        "model_name": selected_name,
        "model_version": "synthetic-case-link-readonly-v1.0",
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "project": "Police Case Intelligence System",
        "dataset": str(DATASET_PATH),
        "dataset_type": "synthetic",
        "total_training_pairs": EXPECTED_TOTAL_PAIRS,
        "feature_columns": FEATURE_COLUMNS,
        "class_labels": LABEL_ORDER,
        "link_labels": sorted(LINK_LABELS),
        "random_seed": SEED,
        "split_method": "scenario_group_based",
        "evaluation_method": (
            "Held-out test metrics from scenario-wise split. "
            "Final saved artifact is refitted on all labeled pairs."
        ),
        "selected_model_test_metrics": model_results[
            selected_name
        ],
        "important_limitation": (
            "This model was trained and evaluated using synthetic "
            "data only. Its metrics do not establish real-world "
            "police investigation performance. Predictions are "
            "candidate leads for authorized human review only."
        ),
    }

    with open(
        METADATA_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            json_safe(metadata),
            file,
            indent=4,
            ensure_ascii=False,
        )

    print("[PASS] New model saved:")
    print(MODEL_PATH)

    print("\n[PASS] New metadata saved:")
    print(METADATA_PATH)


# ============================================================
# 13. SAVE COMPLETE TRAINING REPORT
# ============================================================

def save_training_report(
    validation_results: dict[str, Any],
    split_info: dict[str, Any],
    model_results: dict[str, Any],
    selected_name: str,
) -> None:

    report = {
        "report_title": (
            "Read-Only Synthetic Case Pair ML Training Report"
        ),
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "project": "Police Case Intelligence System",
        "sklearn_version": sklearn.__version__,
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
        "validation": validation_results,
        "split": split_info,
        "model_comparison": model_results,
        "selected_model": selected_name,
        "output_files": {
            "model": str(MODEL_PATH),
            "metadata": str(METADATA_PATH),
            "report": str(REPORT_PATH),
            "heldout_predictions": str(PREDICTIONS_PATH),
        },
        "safety": {
            "original_dataset_modified": False,
            "mysql_database_modified": False,
            "mysql_connection_used": False,
            "existing_model_directory_overwritten": False,
            "generator_executed": False,
            "existing_validation_script_executed": False,
        },
        "research_limitation": (
            "All evaluation results are based on synthetic data. "
            "They must not be presented as validated real-world "
            "police case-linking performance."
        ),
    }

    with open(
        REPORT_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            json_safe(report),
            file,
            indent=4,
            ensure_ascii=False,
        )

    print("\n[PASS] Training report saved:")
    print(REPORT_PATH)


# ============================================================
# 14. MAIN
# ============================================================

def main() -> None:

    print_heading(
        "POLICE CASE INTELLIGENCE SYSTEM - READ-ONLY ML TRAINING"
    )

    print("[SAFETY] Original dataset will not be modified.")
    print("[SAFETY] MySQL database will not be accessed.")
    print("[SAFETY] Existing model files will not be overwritten.")

    # Step 1: Read dataset.
    df = load_dataset()

    # Step 2: Validate dataset.
    validation_results = validate_dataset(df)

    # Step 3: Scenario-wise split in memory.
    train_df, test_df, split_info = create_scenario_split(df)

    # Step 4: Train and compare models.
    (
        selected_evaluation_model,
        selected_name,
        model_results,
        selected_metrics,
    ) = train_and_compare(
        train_df,
        test_df,
    )

    # Step 5: Refit selected model on all labeled pairs.
    final_model = refit_selected_model(
        selected_name,
        df,
    )

    # Step 6: Save predictions from held-out evaluation model.
    save_heldout_predictions(
        selected_evaluation_model,
        test_df,
    )

    # Step 7: Save final model and metadata.
    save_model_and_metadata(
        final_model,
        selected_name,
        validation_results,
        split_info,
        model_results,
    )

    # Step 8: Save report.
    save_training_report(
        validation_results,
        split_info,
        model_results,
        selected_name,
    )

    print_heading("TRAINING AND VALIDATION COMPLETED")

    print("[SUCCESS] Dataset validation passed.")
    print("[SUCCESS] Scenario-wise split completed.")
    print("[SUCCESS] Logistic Regression evaluated.")
    print("[SUCCESS] Random Forest evaluated.")
    print(f"[SUCCESS] Selected model: {selected_name}")

    print("\nNew output directory:")
    print(OUTPUT_DIR)

    print("\nOriginal CSV and MySQL database were not modified.")

    print(
        "\nNOTE: Model predictions are research-level candidate "
        "leads only. Authorized human review is required."
    )


if __name__ == "__main__":
    main()
