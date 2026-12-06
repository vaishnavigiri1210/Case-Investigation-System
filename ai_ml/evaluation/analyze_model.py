
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    roc_auc_score,
    average_precision_score,
    precision_recall_curve,
)
from sklearn.inspection import permutation_importance


# ---------------------------------------------------------
# PROJECT PATHS
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_ml.features import MODEL_FEATURE_COLUMNS


AI_ML_DIR = PROJECT_ROOT / "ai_ml"

DATASET_PATH = (
    AI_ML_DIR / "dataset" / "fir_pair_dataset.csv"
)

MODEL_PATH = (
    AI_ML_DIR
    / "models"
    / "saved_models"
    / "best_model.joblib"
)

METADATA_PATH = (
    AI_ML_DIR
    / "models"
    / "saved_models"
    / "model_metadata.json"
)

REPORT_DIR = (
    AI_ML_DIR / "evaluation" / "reports"
)

THRESHOLD_REPORT_PATH = (
    REPORT_DIR / "threshold_analysis.csv"
)

IMPORTANCE_REPORT_PATH = (
    REPORT_DIR / "feature_importance.csv"
)

ANALYSIS_JSON_PATH = (
    REPORT_DIR / "model_analysis.json"
)

PR_CURVE_PATH = (
    REPORT_DIR / "precision_recall_curve.png"
)


# ---------------------------------------------------------
# THRESHOLD METRICS
# ---------------------------------------------------------

def calculate_threshold_metrics(
    y_true,
    probabilities,
    threshold,
):
    predictions = (
        probabilities >= threshold
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_true,
        predictions,
        labels=[0, 1],
    ).ravel()

    return {
        "threshold": float(threshold),

        "accuracy": float(
            accuracy_score(
                y_true,
                predictions,
            )
        ),

        "precision": float(
            precision_score(
                y_true,
                predictions,
                zero_division=0,
            )
        ),

        "recall": float(
            recall_score(
                y_true,
                predictions,
                zero_division=0,
            )
        ),

        "f1_score": float(
            f1_score(
                y_true,
                predictions,
                zero_division=0,
            )
        ),

        "false_positive_rate": float(
            fp / (fp + tn)
            if (fp + tn)
            else 0.0
        ),

        "true_positive": int(tp),
        "false_positive": int(fp),
        "true_negative": int(tn),
        "false_negative": int(fn),
    }


# ---------------------------------------------------------
# PRECISION RECALL CURVE
# ---------------------------------------------------------

def save_precision_recall_curve(
    y_true,
    probabilities,
):
    import matplotlib # type: ignore

    matplotlib.use("Agg")

    import matplotlib.pyplot as plt # type: ignore

    precision, recall, thresholds = (
        precision_recall_curve(
            y_true,
            probabilities,
        )
    )

    average_precision = (
        average_precision_score(
            y_true,
            probabilities,
        )
    )

    plt.figure(figsize=(8, 6))

    plt.plot(
        recall,
        precision,
        label=(
            f"Average Precision = "
            f"{average_precision:.4f}"
        ),
    )

    plt.xlabel("Recall")
    plt.ylabel("Precision")

    plt.title(
        "Precision-Recall Curve - FIR Pair Model"
    )

    plt.xlim(0, 1)
    plt.ylim(0, 1.05)

    plt.grid(True)
    plt.legend()
    plt.tight_layout()

    plt.savefig(
        PR_CURVE_PATH,
        dpi=200,
    )

    plt.close()

    return {
        "average_precision": float(
            average_precision
        ),

        "curve_file": str(
            PR_CURVE_PATH
        ),

        "threshold_count": int(
            len(thresholds)
        ),
    }


# ---------------------------------------------------------
# FEATURE IMPORTANCE
# ---------------------------------------------------------

def calculate_feature_importance(
    model,
    x_test,
    y_test,
):
    result = permutation_importance(
        model,
        x_test,
        y_test,
        scoring="f1",
        n_repeats=20,
        random_state=42,
        n_jobs=-1,
    )

    importance_df = pd.DataFrame({
        "feature": MODEL_FEATURE_COLUMNS,

        "importance_mean": (
            result.importances_mean
        ),

        "importance_std": (
            result.importances_std
        ),
    })

    importance_df = importance_df.sort_values(
        "importance_mean",
        ascending=False,
    )

    importance_df.to_csv(
        IMPORTANCE_REPORT_PATH,
        index=False,
        encoding="utf-8",
    )

    return importance_df


# ---------------------------------------------------------
# MAIN ANALYSIS
# ---------------------------------------------------------

def main():

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 65)
    print("FIR MODEL DIAGNOSTIC ANALYSIS")
    print("=" * 65)

    # Check required files.
    required_files = [
        DATASET_PATH,
        MODEL_PATH,
        METADATA_PATH,
    ]

    for path in required_files:

        if not path.exists():

            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

    # Load metadata.
    with open(
        METADATA_PATH,
        "r",
        encoding="utf-8",
    ) as file:

        metadata = json.load(file)

    metadata_features = metadata.get(
        "feature_columns"
    )

    # Validate metadata if feature list exists.
    if (
        metadata_features is not None
        and metadata_features != MODEL_FEATURE_COLUMNS
    ):

        raise RuntimeError(
            "Model feature columns do not match "
            "current features.py.\n"
            f"Metadata: {metadata_features}\n"
            f"Current: {MODEL_FEATURE_COLUMNS}\n"
            "Retrain the model before analysis."
        )

    # Load model and dataset.
    model = joblib.load(
        MODEL_PATH
    )

    dataset = pd.read_csv(
        DATASET_PATH
    )

    print("\nDataset loaded:", DATASET_PATH)
    print("Model loaded:", MODEL_PATH)

    print(
        "Model version:",
        metadata.get(
            "model_version",
            "Not specified",
        ),
    )

    # Validate columns.
    required_columns = (
        MODEL_FEATURE_COLUMNS
        + ["label", "partition"]
    )

    missing_columns = [
        column
        for column in required_columns
        if column not in dataset.columns
    ]

    if missing_columns:

        raise RuntimeError(
            f"Dataset missing columns: "
            f"{missing_columns}"
        )

    # Use existing test partition.
    test_df = dataset[
        dataset["partition"] == "test"
    ].copy()

    if test_df.empty:

        raise RuntimeError(
            "No test partition found in dataset."
        )

    x_test = test_df[
        MODEL_FEATURE_COLUMNS
    ]

    y_test = test_df[
        "label"
    ].astype(int)

    if y_test.nunique() < 2:

        raise RuntimeError(
            "Test partition must contain "
            "both positive and negative classes."
        )

    # Predict probabilities.
    probabilities = model.predict_proba(
        x_test
    )[:, 1]

    # -----------------------------------------------------
    # THRESHOLD ANALYSIS
    # -----------------------------------------------------

    thresholds = np.round(
        np.arange(
            0.10,
            0.91,
            0.05,
        ),
        2,
    )

    threshold_rows = [
        calculate_threshold_metrics(
            y_test,
            probabilities,
            threshold,
        )
        for threshold in thresholds
    ]

    threshold_df = pd.DataFrame(
        threshold_rows
    )

    threshold_df.to_csv(
        THRESHOLD_REPORT_PATH,
        index=False,
        encoding="utf-8",
    )

    print("\n" + "=" * 65)
    print("THRESHOLD ANALYSIS")
    print("=" * 65)

    print(
        threshold_df.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    # -----------------------------------------------------
    # ROC-AUC AND PR ANALYSIS
    # -----------------------------------------------------

    roc_auc = float(
        roc_auc_score(
            y_test,
            probabilities,
        )
    )

    pr_result = save_precision_recall_curve(
        y_test,
        probabilities,
    )

    print("\n" + "=" * 65)
    print("PRECISION-RECALL ANALYSIS")
    print("=" * 65)

    print(
        "Average Precision:",
        round(
            pr_result["average_precision"],
            4,
        ),
    )

    print(
        "ROC-AUC:",
        round(
            roc_auc,
            4,
        ),
    )

    # -----------------------------------------------------
    # PERMUTATION FEATURE IMPORTANCE
    # -----------------------------------------------------

    importance_df = calculate_feature_importance(
        model,
        x_test,
        y_test,
    )

    print("\n" + "=" * 65)
    print("PERMUTATION FEATURE IMPORTANCE")
    print("=" * 65)

    print(
        importance_df.to_string(
            index=False,
            float_format=lambda x: f"{x:.6f}",
        )
    )

    # -----------------------------------------------------
    # FINAL REPORT
    # -----------------------------------------------------

    report = {
        "model_name": metadata.get(
            "model_name"
        ),

        "model_version": metadata.get(
            "model_version"
        ),

        "experiment": metadata.get(
            "experiment",
            "baseline_analysis",
        ),

        "test_pair_count": int(
            len(test_df)
        ),

        "positive_test_count": int(
            y_test.sum()
        ),

        "negative_test_count": int(
            (y_test == 0).sum()
        ),

        "roc_auc": roc_auc,

        "average_precision": (
            pr_result["average_precision"]
        ),

        "threshold_analysis": threshold_rows,

        "feature_importance": (
            importance_df.to_dict(
                orient="records"
            )
        ),

        "model_features": (
            MODEL_FEATURE_COLUMNS
        ),

        "excluded_from_model": metadata.get(
            "explanation_only_columns",
            [],
        ),

        "interpretation_warning": (
            "This report uses the existing test partition "
            "for diagnostics. Do not select a final production "
            "threshold using this test partition. Independent "
            "validation data is required."
        ),

        "data_provenance": metadata.get(
            "data_provenance",
            "Refer to model metadata.",
        ),
    }

    with open(
        ANALYSIS_JSON_PATH,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False,
        )

    # -----------------------------------------------------
    # COMPLETION
    # -----------------------------------------------------

    print("\n" + "=" * 65)
    print("MODEL ANALYSIS COMPLETED")
    print("=" * 65)

    print(
        "Threshold report:",
        THRESHOLD_REPORT_PATH,
    )

    print(
        "Feature importance:",
        IMPORTANCE_REPORT_PATH,
    )

    print(
        "PR curve:",
        PR_CURVE_PATH,
    )

    print(
        "Full report:",
        ANALYSIS_JSON_PATH,
    )


if __name__ == "__main__":
    main()
