
from __future__ import annotations

import json
import random
from itertools import combinations
from pathlib import Path
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
    classification_report,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from features import (
    PROJECT_ROOT,
    ENTITY_FEATURE_COLUMNS,
    MODEL_FEATURE_COLUMNS,
    ALL_FEATURE_COLUMNS,
    get_database_engine,
    fetch_all_training_data,
    build_pair_features,
)


# ---------------------------------------------------------
# PATHS
# ---------------------------------------------------------

AI_ML_DIR = PROJECT_ROOT / "ai_ml"

DATASET_DIR = AI_ML_DIR / "dataset"
MODEL_DIR = AI_ML_DIR / "models" / "saved_models"
REPORT_DIR = AI_ML_DIR / "evaluation" / "reports"

DATASET_PATH = DATASET_DIR / "fir_pair_dataset.csv"
MODEL_PATH = MODEL_DIR / "best_model.joblib"
METADATA_PATH = MODEL_DIR / "model_metadata.json"
REPORT_PATH = REPORT_DIR / "evaluation_report.json"

RANDOM_STATE = 42
TEST_SIZE = 0.20

# Maximum negative pairs retained per positive pair.
NEGATIVE_TO_POSITIVE_RATIO = 5


# ---------------------------------------------------------
# DIRECTORY SETUP
# ---------------------------------------------------------

for directory in [
    DATASET_DIR,
    MODEL_DIR,
    REPORT_DIR,
]:
    directory.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------
# UNION-FIND FOR FIR COMPONENTS
# ---------------------------------------------------------

class UnionFind:
    def __init__(self, items):
        self.parent = {item: item for item in items}
        self.rank = {item: 0 for item in items}

    def find(self, item):
        if self.parent[item] != item:
            self.parent[item] = self.find(
                self.parent[item]
            )

        return self.parent[item]

    def union(self, a, b):
        root_a = self.find(a)
        root_b = self.find(b)

        if root_a == root_b:
            return

        if self.rank[root_a] < self.rank[root_b]:
            root_a, root_b = root_b, root_a

        self.parent[root_b] = root_a

        if self.rank[root_a] == self.rank[root_b]:
            self.rank[root_a] += 1


def build_entity_maps(firs, fir_persons, fir_vehicles):
    """
    Target relationship:
    Two FIRs are positive when they share at least one
    SUSPECT/ACCUSED person ID or one vehicle ID.

    Complainant/victim/witness-only matches are not positive labels.
    """

    suspect_to_firs = {}
    vehicle_to_firs = {}

    for row in fir_persons:
        role = str(row["person_role"] or "").upper()

        if role not in {"SUSPECT", "ACCUSED"}:
            continue

        person_id = int(row["person_id"])
        fir_id = int(row["fir_id"])

        suspect_to_firs.setdefault(
            person_id, set()
        ).add(fir_id)

    for row in fir_vehicles:
        vehicle_id = int(row["vehicle_id"])
        fir_id = int(row["fir_id"])

        vehicle_to_firs.setdefault(
            vehicle_id, set()
        ).add(fir_id)

    fir_ids = [int(fir["id"]) for fir in firs]

    union_find = UnionFind(fir_ids)

    # Connect FIRs sharing suspect/accused IDs.
    for linked_firs in suspect_to_firs.values():
        linked_firs = sorted(linked_firs)

        for fir_a, fir_b in combinations(linked_firs, 2):
            union_find.union(fir_a, fir_b)

    # Connect FIRs sharing vehicle IDs.
    for linked_firs in vehicle_to_firs.values():
        linked_firs = sorted(linked_firs)

        for fir_a, fir_b in combinations(linked_firs, 2):
            union_find.union(fir_a, fir_b)

    components = {}

    for fir_id in fir_ids:
        root = union_find.find(fir_id)
        components.setdefault(root, []).append(fir_id)

    component_by_fir = {}

    for component_number, member_ids in enumerate(
        components.values()
    ):
        for fir_id in member_ids:
            component_by_fir[fir_id] = component_number

    return (
        suspect_to_firs,
        vehicle_to_firs,
        component_by_fir,
        components,
    )


def build_positive_pair_set(
    suspect_to_firs,
    vehicle_to_firs,
):
    positive_pairs = set()

    for linked_firs in suspect_to_firs.values():
        for fir_a, fir_b in combinations(
            sorted(linked_firs), 2
        ):
            positive_pairs.add((fir_a, fir_b))

    for linked_firs in vehicle_to_firs.values():
        for fir_a, fir_b in combinations(
            sorted(linked_firs), 2
        ):
            positive_pairs.add((fir_a, fir_b))

    return positive_pairs


# ---------------------------------------------------------
# COMPONENT-BASED TRAIN / TEST SPLIT
# ---------------------------------------------------------

def split_components(component_by_fir):
    component_ids = sorted(
        set(component_by_fir.values())
    )

    if len(component_ids) < 2:
        raise RuntimeError(
            "Cannot create a leakage-safe train/test split. "
            "The FIR relationship graph has fewer than two "
            "independent components. More independently linked "
            "records or a separately curated evaluation dataset "
            "is required."
        )

    train_components, test_components = train_test_split(
        component_ids,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
    )

    train_components = set(train_components)
    test_components = set(test_components)

    train_fir_ids = {
        fir_id
        for fir_id, component_id in component_by_fir.items()
        if component_id in train_components
    }

    test_fir_ids = {
        fir_id
        for fir_id, component_id in component_by_fir.items()
        if component_id in test_components
    }

    if train_fir_ids & test_fir_ids:
        raise RuntimeError(
            "Component leakage detected. Stopping training."
        )

    return train_fir_ids, test_fir_ids


# ---------------------------------------------------------
# PAIR CREATION
# ---------------------------------------------------------

def create_pairs_for_partition(
    partition_fir_ids,
    fir_by_id,
    positive_pairs,
    fir_persons,
    fir_vehicles,
    partition_name,
):
    """
    Generate positive and negative pairs only within the
    supplied partition.

    Negative pairs are sampled to limit dataset size.
    """

    fir_ids = sorted(partition_fir_ids)

    all_pairs = list(combinations(fir_ids, 2))

    positive = []
    negative = []

    for fir_a, fir_b in all_pairs:
        pair = (fir_a, fir_b)

        if pair in positive_pairs:
            positive.append(pair)
        else:
            negative.append(pair)

    if not positive:
        raise RuntimeError(
            f"{partition_name} partition has no positive pairs. "
            "A valid two-class evaluation cannot be produced."
        )

    rng = random.Random(
        RANDOM_STATE + (
            0 if partition_name == "train" else 1
        )
    )

    max_negative = min(
        len(negative),
        len(positive) * NEGATIVE_TO_POSITIVE_RATIO,
    )

    selected_negative = rng.sample(
        negative,
        max_negative,
    ) if max_negative else []

    selected_pairs = [
        (fir_a, fir_b, 1)
        for fir_a, fir_b in positive
    ]

    selected_pairs.extend(
        (fir_a, fir_b, 0)
        for fir_a, fir_b in selected_negative
    )

    rng.shuffle(selected_pairs)

    records = []

    for fir_a_id, fir_b_id, label in selected_pairs:
        features = build_pair_features(
            fir_by_id[fir_a_id],
            fir_by_id[fir_b_id],
            fir_persons,
            fir_vehicles,
        )

        record = {
            "fir_a_id": fir_a_id,
            "fir_b_id": fir_b_id,
            **features,
            "label": int(label),
            "partition": partition_name,
        }

        records.append(record)

    return records


# ---------------------------------------------------------
# MODEL EVALUATION
# ---------------------------------------------------------

def evaluate_model(model, x_test, y_test):
    predictions = model.predict(x_test)
    probabilities = model.predict_proba(x_test)[:, 1]

    matrix = confusion_matrix(
        y_test,
        predictions,
        labels=[0, 1],
    )

    tn, fp, fn, tp = matrix.ravel()

    false_positive_rate = (
        fp / (fp + tn)
        if (fp + tn) > 0
        else 0.0
    )

    try:
        roc_auc = float(
            roc_auc_score(y_test, probabilities)
        )
    except ValueError:
        roc_auc = None

    return {
        "accuracy": float(
            accuracy_score(y_test, predictions)
        ),
        "precision": float(
            precision_score(
                y_test,
                predictions,
                zero_division=0,
            )
        ),
        "recall": float(
            recall_score(
                y_test,
                predictions,
                zero_division=0,
            )
        ),
        "f1_score": float(
            f1_score(
                y_test,
                predictions,
                zero_division=0,
            )
        ),
        "roc_auc": roc_auc,
        "false_positive_rate": float(
            false_positive_rate
        ),
        "confusion_matrix": {
            "true_negative": int(tn),
            "false_positive": int(fp),
            "false_negative": int(fn),
            "true_positive": int(tp),
        },
        "classification_report": classification_report(
            y_test,
            predictions,
            labels=[0, 1],
            target_names=[
                "No shared suspect/vehicle reference",
                "Shared suspect/vehicle reference",
            ],
            output_dict=True,
            zero_division=0,
        ),
    }


# ---------------------------------------------------------
# MAIN TRAINING PIPELINE
# ---------------------------------------------------------

def main():
    print("=" * 65)
    print("POLICE CASE INTELLIGENCE - ML TRAINING")
    print("=" * 65)

    print("\nConnecting to MySQL...")

    engine = get_database_engine()

    print("Reading existing FIR data...")

    firs, fir_persons, fir_vehicles = (
        fetch_all_training_data(engine)
    )

    print(f"FIR records read: {len(firs)}")
    print(f"FIR-person links read: {len(fir_persons)}")
    print(f"FIR-vehicle links read: {len(fir_vehicles)}")

    if len(firs) < 4:
        raise RuntimeError(
            "Not enough FIR records to create a pair dataset."
        )

    fir_by_id = {
        int(fir["id"]): fir
        for fir in firs
    }

    (
        suspect_to_firs,
        vehicle_to_firs,
        component_by_fir,
        components,
    ) = build_entity_maps(
        firs,
        fir_persons,
        fir_vehicles,
    )

    positive_pairs = build_positive_pair_set(
        suspect_to_firs,
        vehicle_to_firs,
    )

    print(f"Independent relationship components: {len(components)}")
    print(f"Positive pair relationships: {len(positive_pairs)}")

    train_fir_ids, test_fir_ids = split_components(
        component_by_fir
    )

    print(f"Training FIRs: {len(train_fir_ids)}")
    print(f"Testing FIRs: {len(test_fir_ids)}")

    train_records = create_pairs_for_partition(
        train_fir_ids,
        fir_by_id,
        positive_pairs,
        fir_persons,
        fir_vehicles,
        "train",
    )

    test_records = create_pairs_for_partition(
        test_fir_ids,
        fir_by_id,
        positive_pairs,
        fir_persons,
        fir_vehicles,
        "test",
    )

    all_records = train_records + test_records

    dataset = pd.DataFrame(all_records)

    dataset.to_csv(
        DATASET_PATH,
        index=False,
        encoding="utf-8",
    )

    print(f"\nPair dataset saved: {DATASET_PATH}")
    print(f"Total pair rows: {len(dataset)}")

    train_df = dataset[
        dataset["partition"] == "train"
    ].copy()

    test_df = dataset[
        dataset["partition"] == "test"
    ].copy()

    x_train = train_df[MODEL_FEATURE_COLUMNS]
    y_train = train_df["label"].astype(int)

    x_test = test_df[MODEL_FEATURE_COLUMNS]
    y_test = test_df["label"].astype(int)

    if y_train.nunique() < 2 or y_test.nunique() < 2:
        raise RuntimeError(
            "Training or testing partition contains only one class. "
            "Cannot train/evaluate a two-class model reliably."
        )

    # -----------------------------------------------------
    # LOGISTIC REGRESSION
    # -----------------------------------------------------

    print("\nTraining Logistic Regression...")

    logistic_model = Pipeline([
        ("scaler", StandardScaler()),
        (
            "classifier",
            LogisticRegression(
                max_iter=2000,
                class_weight="balanced",
                random_state=RANDOM_STATE,
            ),
        ),
    ])

    logistic_model.fit(x_train, y_train)

    logistic_metrics = evaluate_model(
        logistic_model,
        x_test,
        y_test,
    )

    print("Logistic Regression:")
    print(json.dumps(logistic_metrics, indent=2))

    # -----------------------------------------------------
    # RANDOM FOREST
    # -----------------------------------------------------

    print("\nTraining Random Forest...")

    random_forest_model = RandomForestClassifier(
        n_estimators=300,
        max_depth=10,
        min_samples_split=4,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )

    random_forest_model.fit(x_train, y_train)

    random_forest_metrics = evaluate_model(
        random_forest_model,
        x_test,
        y_test,
    )

    print("Random Forest:")
    print(json.dumps(random_forest_metrics, indent=2))

    # -----------------------------------------------------
    # MODEL SELECTION
    # -----------------------------------------------------

    candidates = {
        "logistic_regression": (
            logistic_model,
            logistic_metrics,
        ),
        "random_forest": (
            random_forest_model,
            random_forest_metrics,
        ),
    }

    best_model_name = max(
        candidates,
        key=lambda name: (
            candidates[name][1]["f1_score"],
            candidates[name][1]["precision"],
            candidates[name][1]["recall"],
        ),
    )

    best_model, best_metrics = candidates[
        best_model_name
    ]

    joblib.dump(
        best_model,
        MODEL_PATH,
    )

    # -----------------------------------------------------
    # METADATA
    # -----------------------------------------------------

    metadata = {
        "model_name": best_model_name,
        "model_version": "2.0.0",
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "target_definition": (
            "Two FIRs share at least one linked SUSPECT/ACCUSED "
            "person ID or one linked vehicle ID."
        ),

        "prediction_meaning": (
            "Context-based candidate score for officer review. "
            "It is not proof of identity, guilt, or involvement."
        ),

        "feature_columns": MODEL_FEATURE_COLUMNS,
        "explanation_only_columns": ENTITY_FEATURE_COLUMNS,
        "all_feature_columns": ALL_FEATURE_COLUMNS,

        "threshold": 0.50,
        "random_state": RANDOM_STATE,
        "test_size": TEST_SIZE,

        "negative_to_positive_ratio": (
            NEGATIVE_TO_POSITIVE_RATIO
        ),

        "fir_count": len(firs),
        "fir_person_link_count": len(fir_persons),
        "fir_vehicle_link_count": len(fir_vehicles),

        "component_count": len(components),
        "training_fir_count": len(train_fir_ids),
        "testing_fir_count": len(test_fir_ids),

        "training_pair_count": len(train_df),
        "testing_pair_count": len(test_df),

        "training_class_distribution": {
            str(key): int(value)
            for key, value in y_train.value_counts().items()
        },

        "testing_class_distribution": {
            str(key): int(value)
            for key, value in y_test.value_counts().items()
        },

        "metrics": {
            "logistic_regression": logistic_metrics,
            "random_forest": random_forest_metrics,
        },

        "data_provenance": (
            "The database records used in this development "
            "evaluation are generated/test records. They are "
            "not verified real police records."
        ),

        "limitations": [
            "The target is shared database reference, not verified real-world identity.",
            "Context features may not contain enough predictive signal.",
            "Metrics from generated/test records do not establish field performance.",
            "Officer review is required before any case-link decision.",
        ],
    }

    with open(
        METADATA_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            metadata,
            file,
            indent=4,
            ensure_ascii=False,
        )

    # -----------------------------------------------------
    # EVALUATION REPORT
    # -----------------------------------------------------

    report = {
        "project": "Police Case Intelligence System",
        "evaluation_version": "2.0.0",
        "best_model": best_model_name,
        "selected_model_metrics": best_metrics,
        "all_model_metrics": {
            "logistic_regression": logistic_metrics,
            "random_forest": random_forest_metrics,
        },
        "feature_columns_used_for_training": (
            MODEL_FEATURE_COLUMNS
        ),
        "excluded_leakage_prone_features": (
            ENTITY_FEATURE_COLUMNS
        ),
        "fir_count": len(firs),
        "pair_count": len(dataset),
        "train_pair_count": len(train_df),
        "test_pair_count": len(test_df),
        "component_count": len(components),
        "data_provenance": metadata["data_provenance"],
        "limitations": metadata["limitations"],
    }

    with open(
        REPORT_PATH,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False,
        )

    engine.dispose()

    print("\n" + "=" * 65)
    print("TRAINING COMPLETED")
    print("=" * 65)

    print(f"Selected model: {best_model_name}")
    print(f"Model saved: {MODEL_PATH}")
    print(f"Metadata saved: {METADATA_PATH}")
    print(f"Evaluation report: {REPORT_PATH}")
    print(f"Dataset: {DATASET_PATH}")

    print("\nExisting FIR records were only read.")
    print("No FIR INSERT, UPDATE, or DELETE was executed.")


if __name__ == "__main__":
    main()
