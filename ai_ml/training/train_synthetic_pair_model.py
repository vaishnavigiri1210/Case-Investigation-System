"""Train and apply an ML model using the generated, scenario-grouped FIR-pair dataset.

Place this file at: ai_ml/training/train_synthetic_pair_model.py
Run from the project root: python ai_ml/training/train_synthetic_pair_model.py

The ground-truth labels remain in ai_ml/dataset/ground_truth_pairs.csv only.
The database receives predictions/scores in case_links, never ground-truth labels.
"""
from __future__ import annotations

import csv
import json
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sqlalchemy import create_engine, text
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "ai_ml" / "dataset"
GROUND_TRUTH_PATH = DATASET_DIR / "ground_truth_pairs.csv"
PREDICTIONS_PATH = DATASET_DIR / "pair_predictions.csv"
MODEL_DIR = ROOT / "ai_ml" / "models" / "saved_models"
MODEL_PATH = MODEL_DIR / "case_pair_model.joblib"
METADATA_PATH = MODEL_DIR / "case_pair_model_metadata.json"
MODEL_VERSION = "synthetic-case-link-v1.0"
SEED = 20261121

FEATURES = [
    "identity_match", "identity_conflict", "identity_missing",
    "vehicle_entity_match", "vehicle_registration_match", "vehicle_color_conflict",
    "evidence_hash_match", "modus_operandi_similarity", "category_match",
    "location_similarity", "name_similarity", "age_conflict",
    "time_similarity", "missing_attribute_count",
]
LABELS = ["STRONG", "PARTIAL", "NON_MATCH"]


def load_env_file() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_engine():
    load_env_file()
    url = os.getenv("DATABASE_URL")
    if not url or not url.startswith("mysql+"):
        raise RuntimeError("DATABASE_URL must be set to a MySQL SQLAlchemy URL in the project-root .env")
    return create_engine(url, pool_pre_ping=True, future=True)


def split_by_scenario_groups(rows: list[dict[str, str]]) -> tuple[list[int], list[int]]:
    """Hold out whole scenario groups so related FIR pairs cannot leak across splits."""
    groups_by_label: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        groups_by_label[row["ground_truth_label"]].append(row["scenario_id"])
    test_groups: set[str] = set()
    rng = random.Random(SEED)
    for label in LABELS:
        groups = sorted(set(groups_by_label[label]))
        rng.shuffle(groups)
        n_test = max(1, round(len(groups) * 0.25))
        test_groups.update(groups[:n_test])
    train_indices = [i for i, row in enumerate(rows) if row["scenario_id"] not in test_groups]
    test_indices = [i for i, row in enumerate(rows) if row["scenario_id"] in test_groups]
    if not train_indices or not test_indices:
        raise RuntimeError("Scenario-group train/test split is empty")
    train_labels = {rows[i]["ground_truth_label"] for i in train_indices}
    test_labels = {rows[i]["ground_truth_label"] for i in test_indices}
    if set(LABELS) - train_labels or set(LABELS) - test_labels:
        raise RuntimeError("Every class must be represented in both train and held-out test groups")
    return train_indices, test_indices


def binary_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_score: np.ndarray) -> dict[str, float | None]:
    y_true_bin = np.asarray([1 if x in {"STRONG", "PARTIAL"} else 0 for x in y_true], dtype=int)
    y_pred_bin = np.asarray([1 if x in {"STRONG", "PARTIAL"} else 0 for x in y_pred], dtype=int)
    tn, fp, fn, tp = confusion_matrix(y_true_bin, y_pred_bin, labels=[0, 1]).ravel()
    auc = None
    if len(set(y_true_bin.tolist())) == 2:
        auc = float(roc_auc_score(y_true_bin, y_score))
    return {
        "accuracy": float(accuracy_score(y_true_bin, y_pred_bin)),
        "precision": float(precision_score(y_true_bin, y_pred_bin, zero_division=0)),
        "recall": float(recall_score(y_true_bin, y_pred_bin, zero_division=0)),
        "f1_score": float(f1_score(y_true_bin, y_pred_bin, zero_division=0)),
        "roc_auc": auc,
        "false_positive_rate": float(fp / (fp + tn)) if (fp + tn) else 0.0,
        "confusion_matrix": {"true_negative": int(tn), "false_positive": int(fp), "false_negative": int(fn), "true_positive": int(tp)},
    }


def as_float(row: dict[str, str], key: str) -> float:
    value = row.get(key, "")
    if value is None or value == "":
        return 0.0
    return float(value)


def main() -> None:
    if not GROUND_TRUTH_PATH.exists():
        raise RuntimeError("ground_truth_pairs.csv not found. Run the dataset generator first.")
    with GROUND_TRUTH_PATH.open("r", newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    if len(rows) != 2000:
        raise RuntimeError(f"Expected 2,000 labeled pairs, found {len(rows)}")
    distribution = Counter(row["ground_truth_label"] for row in rows)
    if distribution != Counter({"STRONG": 400, "PARTIAL": 600, "NON_MATCH": 1000}):
        raise RuntimeError(f"Unexpected label distribution: {distribution}")

    X = np.asarray([[as_float(row, feature) for feature in FEATURES] for row in rows], dtype=float)
    y = np.asarray([row["ground_truth_label"] for row in rows], dtype=object)
    train_idx, test_idx = split_by_scenario_groups(rows)
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    models = {
        "Logistic Regression": Pipeline([
            ("scale", StandardScaler()),
            ("classifier", LogisticRegression(max_iter=3000, class_weight="balanced", random_state=SEED)),
        ]),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, max_depth=8, min_samples_leaf=3,
            class_weight="balanced_subsample", random_state=SEED, n_jobs=-1,
        ),
    }
    comparisons: dict[str, dict[str, Any]] = {}
    fitted: dict[str, Any] = {}
    probabilities: dict[str, np.ndarray] = {}
    predictions: dict[str, np.ndarray] = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        fitted[name] = model
        pred = model.predict(X_test)
        prob = model.predict_proba(X_test)
        classes = list(model.classes_)
        link_score = prob[:, classes.index("STRONG")] + prob[:, classes.index("PARTIAL")]
        metrics = binary_metrics(y_test, pred, link_score)
        metrics["multiclass_accuracy"] = float(accuracy_score(y_test, pred))
        metrics["multiclass_macro_f1"] = float(f1_score(y_test, pred, labels=LABELS, average="macro", zero_division=0))
        metrics["multiclass_confusion_matrix"] = confusion_matrix(y_test, pred, labels=LABELS).tolist()
        comparisons[name] = metrics
        probabilities[name] = prob
        predictions[name] = pred

    selected_name = max(comparisons, key=lambda name: (comparisons[name]["f1_score"], comparisons[name]["accuracy"]))
    selected_model = fitted[selected_name]
    selected_classes = list(selected_model.classes_)
    all_prob = selected_model.predict_proba(X)
    all_predictions = selected_model.predict(X)
    p_link = all_prob[:, selected_classes.index("STRONG")] + all_prob[:, selected_classes.index("PARTIAL")]
    selected_test_metrics = comparisons[selected_name]

    # Mark the group-aware split in the ground-truth manifest. No predictions are written here.
    test_set = set(test_idx)
    for i, row in enumerate(rows):
        row["split"] = "TEST" if i in test_set else "TRAIN"
    fieldnames = list(rows[0].keys())
    with GROUND_TRUTH_PATH.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(selected_model, MODEL_PATH)
    trained_at = datetime.now(timezone.utc).isoformat()
    metadata = {
        "model_name": selected_name,
        "model_version": MODEL_VERSION,
        "trained_at_utc": trained_at,
        "dataset_size": len(rows),
        "train_records": len(train_idx),
        "test_records": len(test_idx),
        "class_distribution": dict(distribution),
        "selected_model_metrics": selected_test_metrics,
        "model_comparison": comparisons,
        "feature_names": FEATURES,
        "positive_class_definition": "STRONG or PARTIAL means a candidate link; NON_MATCH means no link recommendation.",
        "ml_score_definition": "P(STRONG) + P(PARTIAL); not a probability of guilt or proof of a relationship.",
        "final_review_score_formula": "0.60 * math_score + 0.40 * ml_link_probability; a ranking aid only.",
        "split_strategy": "Scenario-group holdout; all pairs from one scenario_id stay in one split.",
        "limitations": [
            "All records are fictional academic synthetic data.",
            "Metrics are held-out synthetic scenario results, not real-world police performance.",
            "A predicted link is an investigative lead only and requires authorized human review.",
            "Ground-truth labels are stored separately from case_links.review_status.",
        ],
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Store model predictions/scores in the existing case_links table. Never write labels there.
    engine = get_engine()
    prediction_rows = []
    with engine.begin() as conn:
        for i, row in enumerate(rows):
            fir1, fir2 = int(row["fir_id_1"]), int(row["fir_id_2"])
            link = conn.execute(text("SELECT id,math_score,explanation FROM case_links WHERE fir_id_1=:fir1 AND fir_id_2=:fir2"),
                                {"fir1": fir1, "fir2": fir2}).mappings().first()
            if not link:
                raise RuntimeError(f"Missing case_links row for pair ({fir1}, {fir2})")
            probs = {str(label): float(all_prob[i][selected_classes.index(label)]) for label in selected_classes}
            predicted_label = str(all_predictions[i])
            link_score = float(p_link[i])
            math_score = float(link["math_score"]) if link["math_score"] is not None else link_score
            final_score = round(0.60 * math_score + 0.40 * link_score, 4)
            try:
                explanation = json.loads(link["explanation"] or "{}")
                if not isinstance(explanation, dict):
                    explanation = {}
            except (json.JSONDecodeError, TypeError):
                explanation = {}
            explanation.update({
                "ml_prediction": predicted_label,
                "ml_probabilities": probs,
                "ml_link_probability": round(link_score, 6),
                "model_version": MODEL_VERSION,
                "human_review_required": True,
            })
            conn.execute(text("""UPDATE case_links
                SET ml_score=:ml_score, final_review_score=:final_score,
                    ml_model_version=:model_version, explanation=:explanation
                WHERE id=:id"""),
                {"ml_score": round(link_score, 4), "final_score": final_score,
                 "model_version": MODEL_VERSION, "explanation": json.dumps(explanation), "id": int(link["id"])})
            prediction_rows.append({
                "fir_id_1": fir1, "fir_id_2": fir2, "scenario_id": row["scenario_id"],
                "split": row["split"], "ground_truth_label": row["ground_truth_label"],
                "predicted_label": predicted_label, "ml_link_probability": round(link_score, 6),
                "math_score": round(math_score, 6), "final_review_score": final_score,
            })
    engine.dispose()

    with PREDICTIONS_PATH.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(prediction_rows[0].keys()))
        writer.writeheader()
        writer.writerows(prediction_rows)

    print("\nMODEL TRAINING AND DATABASE SCORING COMPLETED")
    print(f"Selected model: {selected_name} ({MODEL_VERSION})")
    print(f"Training pairs: {len(train_idx)} | Held-out test pairs: {len(test_idx)}")
    print(f"Held-out binary link F1: {selected_test_metrics['f1_score']:.4f}")
    print(f"Held-out false-positive rate: {selected_test_metrics['false_positive_rate']:.4f}")
    print("Updated case_links: ml_score, final_review_score, ml_model_version, explanation")
    print("Ground-truth labels remain only in ai_ml/dataset/ground_truth_pairs.csv")
    print("Model metadata: ai_ml/models/saved_models/case_pair_model_metadata.json")
    print("Predictions: ai_ml/dataset/pair_predictions.csv")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"MODEL TRAINING FAILED: {exc}", file=sys.stderr)
        raise
