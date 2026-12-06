"""
Police Case Intelligence System
FIR data generation and ML training pipeline.

Run from the project root:
    python ai_ml/data_generator/generate_firs_and_train.py

Required environment variables are loaded from the project-root .env:
    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME

This script:
- preserves existing FIR records;
- adds records only until the configured total target is reached;
- creates linked person and vehicle records;
- creates a labelled FIR-pair dataset from known generated relationships;
- trains Logistic Regression and Random Forest models;
- saves the best model and evaluation metadata.

The generated records are for software testing and model-development only.
They are not genuine police records or verified criminal allegations.
"""

from __future__ import annotations

import json
import os
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta, time
from itertools import combinations
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import joblib
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Engine


# ----------------------------- CONFIGURATION -----------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

TARGET_TOTAL_FIRS = int(os.getenv("FIR_TARGET_TOTAL", "800"))
RANDOM_SEED = int(os.getenv("FIR_RANDOM_SEED", "42"))
PAIR_DATASET_PATH = PROJECT_ROOT / "ai_ml" / "dataset" / "fir_pair_dataset.csv"
MODEL_DIR = PROJECT_ROOT / "ai_ml" / "models" / "saved_models"
REPORT_DIR = PROJECT_ROOT / "ai_ml" / "evaluation" / "reports"

STATIONS = {
    1: {"name": "Shivajinagar", "chief": 2, "investigators": [8, 9, 10]},
    2: {"name": "Kothrud", "chief": 3, "investigators": [11, 12, 13]},
    3: {"name": "Hadapsar", "chief": 4, "investigators": [14, 15, 16]},
    4: {"name": "Kondhwa", "chief": 5, "investigators": [17, 18, 19]},
    5: {"name": "Deccan", "chief": 6, "investigators": [20, 21, 22]},
    6: {"name": "Swargate", "chief": 7, "investigators": [23, 24, 25]},
}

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

INCIDENTS = [
    ("THEFT", "PROPERTY", "Reported mobile phone theft", "A complainant reported that a mobile phone was taken in a public area. The reported circumstances and witness information require verification.", "LOW"),
    ("BURGLARY", "PROPERTY", "Residential burglary complaint", "A property owner reported unauthorised entry into a residence and missing household property. Entry details require investigation.", "HIGH"),
    ("VEHICLE_THEFT", "PROPERTY", "Vehicle theft complaint", "A vehicle owner reported that a vehicle was missing from the stated parking location. Ownership and vehicle details require verification.", "HIGH"),
    ("CYBER_FRAUD", "CYBER", "Online financial fraud complaint", "A complainant reported an unauthorised online transaction. Available transaction and communication records require examination.", "HIGH"),
    ("SNATCHING", "PROPERTY", "Personal property snatching complaint", "A complainant reported that personal belongings were forcibly taken in a public place. Witness information requires verification.", "MEDIUM"),
    ("ASSAULT", "VIOLENT", "Physical assault complaint", "A complainant reported a physical altercation and alleged injuries. Statements and supporting records require investigation.", "MEDIUM"),
    ("FORGERY", "DOCUMENT", "Document forgery complaint", "A complainant reported suspected use of an altered or forged document. The document and circumstances require verification.", "MEDIUM"),
    ("ROBBERY", "VIOLENT", "Robbery complaint", "A complainant reported that property was taken using force or threat. The incident circumstances require investigation.", "CRITICAL"),
]

LOCATIONS = [
    ("Shivajinagar Bus Stand Area", 18.5308, 73.8475),
    ("Kothrud Residential Area", 18.5074, 73.8077),
    ("Hadapsar Market Area", 18.5089, 73.9260),
    ("Kondhwa Main Road", 18.4775, 73.8910),
    ("Deccan Commercial Area", 18.5167, 73.8410),
    ("Swargate Bus Stand Area", 18.5018, 73.8636),
    ("Karve Road", 18.5020, 73.8330),
    ("Magarpatta Road", 18.5150, 73.9270),
    ("Wanowrie Area", 18.4880, 73.9000),
    ("FC Road Area", 18.5204, 73.8410),
    ("Bibwewadi Area", 18.4620, 73.8660),
    ("Pune Station Area", 18.5280, 73.8740),
]

FIRST_NAMES = [
    "Aarav", "Vihaan", "Aditya", "Ishaan", "Rohan", "Sahil", "Omkar",
    "Siddharth", "Nikhil", "Kunal", "Ananya", "Isha", "Sneha", "Pooja",
    "Neha", "Aditi", "Kavya", "Priya", "Mihir", "Tanmay",
]
LAST_NAMES = [
    "Patil", "Deshmukh", "Kulkarni", "Shinde", "Jadhav", "Joshi",
    "Pawar", "More", "Kadam", "Chavan", "Gawade", "Bhosale",
]
VEHICLE_TYPES = ["Motorcycle", "Scooter", "Car", "Hatchback", "Sedan"]
BRANDS = ["Honda", "Hero", "Bajaj", "TVS", "Maruti", "Hyundai", "Tata"]
COLORS = ["Black", "White", "Red", "Blue", "Grey", "Silver"]


def make_engine() -> Engine:
    """Build a SQLAlchemy engine from .env without hardcoding credentials."""
    required = ["DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"]
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(
            "Missing .env settings: " + ", ".join(missing)
            + ". Add these locally; do not paste passwords into chat."
        )

    from sqlalchemy.engine import URL

    url = URL.create(
        "mysql+pymysql",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        database=os.environ["DB_NAME"],
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=os.getenv("DB_ECHO", "false").lower() == "true",
    )


def table_columns(conn, table_name: str) -> set[str]:
    rows = conn.execute(
        text("""
            SELECT COLUMN_NAME
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = :table_name
        """),
        {"table_name": table_name},
    ).fetchall()
    return {row[0] for row in rows}


def ensure_schema(conn) -> None:
    required_columns = {
        "firs": {
            "fir_number", "station_id", "registered_by", "assigned_to",
            "assigned_by", "assigned_at", "title", "description",
            "incident_type", "crime_category", "law_regime",
            "incident_date", "incident_time", "incident_location",
            "city", "district", "state", "latitude", "longitude",
            "modus_operandi", "status", "priority", "remarks",
        },
        "persons": {"id", "full_name", "age", "gender", "contact_number", "address"},
        "vehicles": {"id", "registration_number", "vehicle_type", "brand", "model", "color"},
        "fir_persons": {"fir_id", "person_id", "person_role"},
        "fir_vehicles": {"fir_id", "vehicle_id"},
        "users": {"id"},
        "stations": {"id"},
    }

    for table, expected in required_columns.items():
        actual = table_columns(conn, table)
        if not actual:
            raise RuntimeError(f"Required table `{table}` was not found.")
        missing = expected - actual
        if missing:
            raise RuntimeError(
                f"Table `{table}` is missing columns: {sorted(missing)}. "
                "No records were inserted."
            )


def verify_station_users(conn) -> None:
    station_ids = list(STATIONS)
    user_ids = {1}
    for info in STATIONS.values():
        user_ids.add(info["chief"])
        user_ids.update(info["investigators"])

    found_stations = {
        row[0] for row in conn.execute(
            text("SELECT id FROM stations WHERE id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": station_ids},
        ).fetchall()
    }
    found_users = {
        row[0] for row in conn.execute(
            text("SELECT id FROM users WHERE id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": sorted(user_ids)},
        ).fetchall()
    }

    missing_stations = set(station_ids) - found_stations
    missing_users = user_ids - found_users
    if missing_stations or missing_users:
        raise RuntimeError(
            f"Pre-check failed. Missing station IDs: {sorted(missing_stations)}; "
            f"missing user IDs: {sorted(missing_users)}. "
            "No FIR records were inserted. Verify IDs against your database."
        )


def random_name(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def create_person(conn, rng: random.Random, name: str | None = None) -> int:
    person_name = name or random_name(rng)
    # Unique fictional contact values avoid reusing a real contact number.
    phone = str(9000000000 + rng.randrange(0, 99999999))
    result = conn.execute(
        text("""
            INSERT INTO persons
                (full_name, age, gender, contact_number, address, description)
            VALUES
                (:full_name, :age, :gender, :contact_number, :address, :description)
        """),
        {
            "full_name": person_name,
            "age": rng.randint(19, 65),
            "gender": rng.choice(["Male", "Female"]),
            "contact_number": phone,
            "address": rng.choice(LOCATIONS)[0] + ", Pune, Maharashtra",
            "description": "Person record created for case-linking workflow validation.",
        },
    )
    return int(result.lastrowid)


def create_vehicle(conn, rng: random.Random, group_number: int) -> int:
    # Unique registration number, using a non-operational test-style series.
    registration = f"MH12QZ{group_number:04d}"
    result = conn.execute(
        text("""
            INSERT INTO vehicles
                (registration_number, vehicle_type, brand, model, color, description)
            VALUES
                (:registration_number, :vehicle_type, :brand, :model, :color, :description)
        """),
        {
            "registration_number": registration,
            "vehicle_type": rng.choice(VEHICLE_TYPES),
            "brand": rng.choice(BRANDS),
            "model": rng.choice(["Standard", "Plus", "Sport", "Base"]),
            "color": rng.choice(COLORS),
            "description": "Vehicle record for case relationship testing.",
        },
    )
    return int(result.lastrowid)


def build_fir_records(conn, target_new: int, rng: random.Random) -> list[dict[str, Any]]:
    existing_count = int(conn.execute(text("SELECT COUNT(*) FROM firs")).scalar_one())
    if existing_count >= TARGET_TOTAL_FIRS:
        print(f"FIR target already reached: {existing_count}/{TARGET_TOTAL_FIRS}.")
        return []

    remaining = min(target_new, TARGET_TOTAL_FIRS - existing_count)
    existing_numbers = {
        row[0] for row in conn.execute(text("SELECT fir_number FROM firs")).fetchall()
    }

    # Distribute cases across 100 latent investigation groups. Repeated group
    # entities create known positive relationships for supervised evaluation.
    group_count = min(100, max(1, remaining // 2))
    group_persons: dict[int, int] = {}
    group_vehicles: dict[int, int] = {}

    for group_id in range(group_count):
        group_persons[group_id] = create_person(conn, rng)
        group_vehicles[group_id] = create_vehicle(conn, rng, group_id + 1)

    records: list[dict[str, Any]] = []
    inserted = 0
    number_counter = 1
    base_date = datetime(2024, 1, 1)

    while inserted < remaining:
        group_id = inserted % group_count
        station_id = (inserted % 6) + 1
        station = STATIONS[station_id]
        incident_type, category, title, description, default_priority = rng.choice(INCIDENTS)
        location, latitude, longitude = rng.choice(LOCATIONS)

        incident_dt = base_date + timedelta(
            days=rng.randint(0, 1030),
            minutes=rng.randint(0, 1439),
        )
        # IPC was replaced by BNS with effect from 1 July 2024.
        law_regime = "IPC" if incident_dt.date() < datetime(2024, 7, 1).date() else "BNS"

        while True:
            fir_number = f"FIR-2026-{number_counter:04d}"
            number_counter += 1
            if fir_number not in existing_numbers:
                existing_numbers.add(fir_number)
                break

        investigator = station["investigators"][inserted % len(station["investigators"])]
        chief = station["chief"]
        status = rng.choices(
            ["REGISTERED", "UNDER_INVESTIGATION", "PENDING", "SOLVED", "CLOSED"],
            weights=[20, 40, 20, 15, 5],
            k=1,
        )[0]
        priority = default_priority if rng.random() < 0.65 else rng.choice(
            ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
        )
        # Group-specific recurring modus operandi and a little controlled variation.
        modus = (
            f"Reported {incident_type.lower().replace('_', ' ')} incident; "
            f"similar approach and circumstances require officer verification."
        )
        if rng.random() < 0.25:
            modus += " A witness reported a vehicle in the vicinity."

        result = conn.execute(
            text("""
                INSERT INTO firs (
                    fir_number, station_id, registered_by, assigned_to,
                    assigned_by, assigned_at, title, description,
                    incident_type, crime_category, law_regime,
                    incident_date, incident_time, incident_location,
                    city, district, state, latitude, longitude,
                    modus_operandi, status, priority, remarks
                ) VALUES (
                    :fir_number, :station_id, :registered_by, :assigned_to,
                    :assigned_by, :assigned_at, :title, :description,
                    :incident_type, :crime_category, :law_regime,
                    :incident_date, :incident_time, :incident_location,
                    :city, :district, :state, :latitude, :longitude,
                    :modus_operandi, :status, :priority, :remarks
                )
            """),
            {
                "fir_number": fir_number,
                "station_id": station_id,
                "registered_by": chief,
                "assigned_to": investigator,
                "assigned_by": chief,
                "assigned_at": datetime.now(),
                "title": title,
                "description": description,
                "incident_type": incident_type,
                "crime_category": category,
                "law_regime": law_regime,
                "incident_date": incident_dt,
                "incident_time": incident_dt.time(),
                "incident_location": location,
                "city": "Pune",
                "district": "Pune",
                "state": "Maharashtra",
                "latitude": latitude,
                "longitude": longitude,
                "modus_operandi": modus,
                "status": status,
                "priority": priority,
                "remarks": "Record generated for controlled system testing.",
            },
        )
        fir_id = int(result.lastrowid)

        complainant_id = create_person(conn, rng)
        suspect_id = group_persons[group_id]
        conn.execute(
            text("""
                INSERT INTO fir_persons (fir_id, person_id, person_role, remarks)
                VALUES (:fir_id, :person_id, 'COMPLAINANT', :remarks)
            """),
            {
                "fir_id": fir_id,
                "person_id": complainant_id,
                "remarks": "Complainant relationship recorded for this FIR.",
            },
        )
        conn.execute(
            text("""
                INSERT INTO fir_persons (fir_id, person_id, person_role, remarks)
                VALUES (:fir_id, :person_id, 'SUSPECT', :remarks)
            """),
            {
                "fir_id": fir_id,
                "person_id": suspect_id,
                "remarks": "Reported suspect identity; not a finding of guilt.",
            },
        )

        vehicle_id = group_vehicles[group_id]
        conn.execute(
            text("""
                INSERT INTO fir_vehicles (fir_id, vehicle_id, remarks)
                VALUES (:fir_id, :vehicle_id, :remarks)
            """),
            {
                "fir_id": fir_id,
                "vehicle_id": vehicle_id,
                "remarks": "Vehicle mentioned in the reported incident; verification required.",
            },
        )

        records.append({
            "fir_id": fir_id,
            "fir_number": fir_number,
            "group_id": group_id,
            "station_id": station_id,
            "incident_type": incident_type,
            "crime_category": category,
            "location": location,
            "modus_operandi": modus,
            "description": description,
            "incident_datetime": incident_dt.isoformat(),
            "priority": priority,
            "suspect_id": suspect_id,
            "vehicle_id": vehicle_id,
        })
        inserted += 1

    print(f"Inserted {inserted} FIR records and their person/vehicle relationships.")
    return records


def similarity_text(a: str, b: str) -> float:
    a_tokens = set(re.findall(r"[a-z0-9]+", (a or "").lower()))
    b_tokens = set(re.findall(r"[a-z0-9]+", (b or "").lower()))
    if not a_tokens and not b_tokens:
        return 0.0
    return len(a_tokens & b_tokens) / max(1, len(a_tokens | b_tokens))


def pair_features(a: dict[str, Any], b: dict[str, Any]) -> dict[str, float]:
    same_person = float(a["suspect_id"] == b["suspect_id"])
    same_vehicle = float(a["vehicle_id"] == b["vehicle_id"])
    same_location = float(a["location"] == b["location"])
    same_city = 1.0  # All generated records are in Pune.
    same_district = 1.0
    same_station = float(a["station_id"] == b["station_id"])
    same_type = float(a["incident_type"] == b["incident_type"])
    same_category = float(a["crime_category"] == b["crime_category"])
    modus_similarity = similarity_text(a["modus_operandi"], b["modus_operandi"])
    description_similarity = similarity_text(a["description"], b["description"])

    da = datetime.fromisoformat(a["incident_datetime"])
    db = datetime.fromisoformat(b["incident_datetime"])
    day_gap = abs((da.date() - db.date()).days)
    date_similarity = max(0.0, 1.0 - day_gap / 365.0)
    minute_a = da.hour * 60 + da.minute
    minute_b = db.hour * 60 + db.minute
    minute_gap = min(abs(minute_a - minute_b), 1440 - abs(minute_a - minute_b))
    time_similarity = 1.0 - minute_gap / 720.0

    values = [
        same_person, same_person, same_vehicle, same_location,
        same_city, same_district, modus_similarity, same_type,
        same_category, description_similarity, time_similarity,
        date_similarity, 1.0, 0.0, same_station,
        float(a["priority"] == b["priority"]),
    ]
    return dict(zip(FEATURE_COLUMNS, values))


def create_pair_dataset(records: list[dict[str, Any]]) -> pd.DataFrame:
    if len(records) < 10:
        raise RuntimeError("At least 10 generated FIR records are required for model training.")

    by_group: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_group[record["group_id"]].append(record)

    group_ids = np.array(sorted(by_group))
    if len(group_ids) < 5:
        raise RuntimeError("Not enough independent relationship groups for a train/test split.")

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_SEED)
    train_idx, test_idx = next(splitter.split(group_ids, groups=group_ids))
    train_groups = set(group_ids[train_idx])
    test_groups = set(group_ids[test_idx])

    rng = random.Random(RANDOM_SEED)
    rows: list[dict[str, Any]] = []

    def add_partition(partition_groups: set[int], partition_name: str) -> None:
        partition_records = [
            item for gid in partition_groups for item in by_group[gid]
        ]
        positive_pairs = []
        for gid in partition_groups:
            positive_pairs.extend(combinations(by_group[gid], 2))

        negative_pairs = []
        for i, first in enumerate(partition_records):
            for second in partition_records[i + 1:]:
                if first["group_id"] != second["group_id"]:
                    negative_pairs.append((first, second))

        if not positive_pairs or not negative_pairs:
            raise RuntimeError(f"Could not form both classes in {partition_name} partition.")

        # Balanced samples keep the model from learning the majority class only.
        sample_count = min(5000, len(positive_pairs), len(negative_pairs))
        selected_positive = rng.sample(positive_pairs, sample_count)
        selected_negative = rng.sample(negative_pairs, sample_count)

        for label, pairs in ((1, selected_positive), (0, selected_negative)):
            for first, second in pairs:
                row = pair_features(first, second)
                row["label"] = label
                row["partition"] = partition_name
                row["fir_a"] = first["fir_number"]
                row["fir_b"] = second["fir_number"]
                rows.append(row)

    add_partition(train_groups, "train")
    add_partition(test_groups, "test")

    df = pd.DataFrame(rows)
    PAIR_DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(PAIR_DATASET_PATH, index=False)
    print(f"Saved {len(df)} labelled FIR pairs to: {PAIR_DATASET_PATH}")
    return df


def train_and_evaluate(df: pd.DataFrame) -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    train_df = df[df["partition"] == "train"]
    test_df = df[df["partition"] == "test"]

    X_train = train_df[FEATURE_COLUMNS].astype(float)
    y_train = train_df["label"].astype(int)
    X_test = test_df[FEATURE_COLUMNS].astype(float)
    y_test = test_df["label"].astype(int)

    models = {
        "logistic_regression": Pipeline([
            ("scaler", StandardScaler()),
            ("classifier", LogisticRegression(
                max_iter=2000,
                class_weight="balanced",
                random_state=RANDOM_SEED,
            )),
        ]),
        "random_forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=12,
            min_samples_split=4,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=RANDOM_SEED,
            n_jobs=-1,
        ),
    }

    results = {}
    best_name = None
    best_model = None
    best_f1 = -1.0

    for name, model in models.items():
        model.fit(X_train, y_train)
        predictions = model.predict(X_test)
        probabilities = model.predict_proba(X_test)[:, 1]

        metrics = {
            "accuracy": float(accuracy_score(y_test, predictions)),
            "precision": float(precision_score(y_test, predictions, zero_division=0)),
            "recall": float(recall_score(y_test, predictions, zero_division=0)),
            "f1": float(f1_score(y_test, predictions, zero_division=0)),
            "roc_auc": float(roc_auc_score(y_test, probabilities)),
            "confusion_matrix": confusion_matrix(y_test, predictions).tolist(),
            "classification_report": classification_report(
                y_test, predictions, output_dict=True, zero_division=0
            ),
        }
        results[name] = metrics
        print(f"\n{name}")
        print(json.dumps(metrics, indent=2))

        if metrics["f1"] > best_f1:
            best_f1 = metrics["f1"]
            best_name = name
            best_model = model

    model_path = MODEL_DIR / "best_model.joblib"
    metadata_path = MODEL_DIR / "model_metadata.json"

    joblib.dump(best_model, model_path)
    metadata = {
        "model_name": best_name,
        "feature_columns": FEATURE_COLUMNS,
        "target_total_firs": TARGET_TOTAL_FIRS,
        "training_rows": int(len(train_df)),
        "testing_rows": int(len(test_df)),
        "dataset_path": str(PAIR_DATASET_PATH),
        "model_path": str(model_path),
        "dataset_origin": "programmatically_generated_for_controlled_testing",
        "metrics": results,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "warning": (
            "Metrics describe controlled generated data only. "
            "They do not establish real-world police investigation performance."
        ),
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (REPORT_DIR / "evaluation_report.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    print("\nTraining completed.")
    print(f"Selected model: {best_name}")
    print(f"Saved model: {model_path}")
    print(f"Saved metadata: {metadata_path}")


def main() -> None:
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    engine = make_engine()
    rng = random.Random(RANDOM_SEED)

    print("Connecting to MySQL and checking required tables...")
    with engine.begin() as conn:
        ensure_schema(conn)
        verify_station_users(conn)

        current_count = int(conn.execute(text("SELECT COUNT(*) FROM firs")).scalar_one())
        if current_count > TARGET_TOTAL_FIRS:
            print(
                f"Database already contains {current_count} FIRs, above target "
                f"{TARGET_TOTAL_FIRS}. No FIR data will be inserted."
            )
            return

        new_records = build_fir_records(
            conn,
            target_new=TARGET_TOTAL_FIRS - current_count,
            rng=rng,
        )

    with engine.connect() as conn:
        final_count = int(conn.execute(text("SELECT COUNT(*) FROM firs")).scalar_one())

    print(f"\nFIR count after generation: {final_count}/{TARGET_TOTAL_FIRS}")

    if new_records:
        pair_df = create_pair_dataset(new_records)
        train_and_evaluate(pair_df)
    elif PAIR_DATASET_PATH.exists():
        print("No new FIRs were needed. Reusing the existing pair dataset for training.")
        pair_df = pd.read_csv(PAIR_DATASET_PATH)
        train_and_evaluate(pair_df)
    else:
        print(
            "The FIR target is already reached, but no saved pair dataset exists. "
            "No database records were changed. Generate the pair dataset from a "
            "fresh controlled data run or restore the previously saved dataset."
        )

    engine.dispose()


if __name__ == "__main__":
    main()
