
import os
import re
import json
from itertools import combinations
from pathlib import Path
from collections import defaultdict

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DB_URL = os.getenv("DATABASE_URL")

if DB_URL:
    engine = create_engine(DB_URL, pool_pre_ping=True)
else:
    engine = create_engine(
        URL.create(
            drivername="mysql+pymysql",
            username=os.getenv("DB_USER") or os.getenv("DB_USERNAME"),
            password=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3307")),
            database=os.getenv("DB_NAME", "case-system"),
        ),
        pool_pre_ping=True,
    )

# Candidate generation threshold (0 to 1)
THRESHOLD = float(os.getenv("CASE_LINK_THRESHOLD", "0.30"))

WEIGHTS = {
    "persons": 0.30,
    "vehicles": 0.25,
    "evidence": 0.20,
    "location": 0.15,
    "modus_operandi": 0.10,
}

BATCH_SIZE = 500


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def normalize_text(value):
    if not value:
        return set()

    value = str(value).lower()
    return set(re.findall(r"[a-z0-9]+", value))


def jaccard_similarity(a, b):
    if not a or not b:
        return None

    union = a | b

    if not union:
        return None

    return len(a & b) / len(union)


def compare_attribute(name, set_a, set_b):
    similarity = jaccard_similarity(set_a, set_b)

    if similarity is None:
        return None

    if set_a & set_b:
        return {
            "name": name,
            "similarity": round(similarity, 4),
            "common": sorted(set_a & set_b),
        }

    return {
        "name": name,
        "similarity": 0.0,
        "common": [],
    }


# --------------------------------------------------
# LOAD EXISTING FIR DATA
# --------------------------------------------------

def load_firs(conn):
    rows = conn.execute(text("""
        SELECT
            id,
            fir_number,
            incident_location,
            city,
            district,
            modus_operandi
        FROM firs
        ORDER BY id
    """)).mappings().all()

    return {row["id"]: dict(row) for row in rows}


def load_mapping_sets(conn, query, key_column):
    result = defaultdict(set)

    rows = conn.execute(text(query)).mappings().all()

    for row in rows:
        if row["fir_id"] is not None and row[key_column] is not None:
            result[row["fir_id"]].add(str(row[key_column]).strip())

    return result


def load_all_attributes(conn, firs):
    persons = load_mapping_sets(
        conn,
        """
        SELECT fir_id, person_id
        FROM fir_persons
        """,
        "person_id",
    )

    vehicles = load_mapping_sets(
        conn,
        """
        SELECT fir_id, vehicle_id
        FROM fir_vehicles
        """,
        "vehicle_id",
    )

    evidence = load_mapping_sets(
        conn,
        """
        SELECT fir_id, file_hash
        FROM evidence
        WHERE fir_id IS NOT NULL
          AND file_hash IS NOT NULL
          AND file_hash <> ''
        """,
        "file_hash",
    )

    locations = {}
    modus = {}

    for fir_id, fir in firs.items():
        locations[fir_id] = normalize_text(
            " ".join(filter(None, [
                fir.get("incident_location"),
                fir.get("city"),
                fir.get("district"),
            ]))
        )

        modus[fir_id] = normalize_text(
            fir.get("modus_operandi")
        )

    return persons, vehicles, evidence, locations, modus


# --------------------------------------------------
# COMPARE TWO FIR RECORDS
# --------------------------------------------------

def compare_firs(id_a, id_b, attributes):
    persons, vehicles, evidence, locations, modus = attributes

    pairs = {
        "persons": (persons.get(id_a, set()), persons.get(id_b, set())),
        "vehicles": (vehicles.get(id_a, set()), vehicles.get(id_b, set())),
        "evidence": (evidence.get(id_a, set()), evidence.get(id_b, set())),
        "location": (locations.get(id_a, set()), locations.get(id_b, set())),
        "modus_operandi": (modus.get(id_a, set()), modus.get(id_b, set())),
    }

    weighted_total = 0.0
    active_weight = 0.0

    matched = []
    different = []
    missing = []

    for name, (set_a, set_b) in pairs.items():
        result = compare_attribute(name, set_a, set_b)

        if result is None:
            missing.append(name)
            continue

        weight = WEIGHTS[name]

        weighted_total += result["similarity"] * weight
        active_weight += weight

        if result["common"]:
            matched.append(result)
        else:
            different.append(name)

    if active_weight == 0:
        return None

    score = weighted_total / active_weight

    return {
        "score": round(score, 4),
        "matched": matched,
        "different": different,
        "missing": missing,
    }


# --------------------------------------------------
# EXISTING CASE LINKS
# --------------------------------------------------

def load_existing_links(conn):
    rows = conn.execute(text("""
        SELECT fir_id_1, fir_id_2
        FROM case_links
    """)).all()

    existing = set()

    for a, b in rows:
        existing.add((min(a, b), max(a, b)))

    return existing


# --------------------------------------------------
# VALIDATE ML COLUMNS
# --------------------------------------------------

def validate_schema(conn):
    rows = conn.execute(text("""
        SELECT COLUMN_NAME, IS_NULLABLE
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'case_links'
          AND COLUMN_NAME IN ('ml_score', 'final_review_score')
    """)).mappings().all()

    nullable = {
        row["COLUMN_NAME"]: row["IS_NULLABLE"]
        for row in rows
    }

    for column in ("ml_score", "final_review_score"):
        if nullable.get(column) != "YES":
            raise RuntimeError(
                f"{column} is not nullable. "
                "Integrate the actual ML prediction model before "
                "generating links. No artificial ML score will be inserted."
            )


# --------------------------------------------------
# INSERT CANDIDATE LINKS
# --------------------------------------------------

INSERT_SQL = text("""
    INSERT INTO case_links (
        fir_id_1,
        fir_id_2,
        math_score,
        ml_score,
        final_review_score,
        matched_attributes,
        different_attributes,
        missing_attributes,
        explanation,
        ml_model_version,
        review_status
    )
    VALUES (
        :fir_id_1,
        :fir_id_2,
        :math_score,
        NULL,
        NULL,
        :matched_attributes,
        :different_attributes,
        :missing_attributes,
        :explanation,
        NULL,
        'PENDING'
    )
""")


def main():
    inserted = 0
    skipped_existing = 0
    below_threshold = 0
    compared = 0

    with engine.begin() as conn:
        validate_schema(conn)

        firs = load_firs(conn)

        print(f"\nExisting FIR records: {len(firs)}")

        if len(firs) < 2:
            print("At least two FIR records are required.")
            return

        attributes = load_all_attributes(conn, firs)
        existing = load_existing_links(conn)

        print(f"Existing case links: {len(existing)}")
        print("Comparing FIR pairs...\n")

        batch = []

        for id_a, id_b in combinations(sorted(firs), 2):
            compared += 1
            pair = (id_a, id_b)

            if pair in existing:
                skipped_existing += 1
                continue

            result = compare_firs(id_a, id_b, attributes)

            if result is None or result["score"] < THRESHOLD:
                below_threshold += 1
                continue

            fir_a = firs[id_a]
            fir_b = firs[id_b]

            explanation = (
                f"Candidate link generated through weighted "
                f"similarity analysis. "
                f"FIRs: {fir_a['fir_number']} and {fir_b['fir_number']}. "
                f"Math score: {result['score']:.4f}. "
                f"Human review required."
            )

            batch.append({
                "fir_id_1": id_a,
                "fir_id_2": id_b,
                "math_score": result["score"],
                "matched_attributes": json.dumps(result["matched"]),
                "different_attributes": json.dumps(result["different"]),
                "missing_attributes": json.dumps(result["missing"]),
                "explanation": explanation,
            })

            existing.add(pair)

            if len(batch) >= BATCH_SIZE:
                conn.execute(INSERT_SQL, batch)
                inserted += len(batch)
                batch.clear()

        if batch:
            conn.execute(INSERT_SQL, batch)
            inserted += len(batch)

        counts = conn.execute(text("""
            SELECT
                COUNT(*) AS total_links,
                SUM(review_status = 'PENDING') AS pending,
                SUM(review_status = 'ACCEPTED') AS accepted,
                SUM(review_status = 'REJECTED') AS rejected,
                SUM(review_status = 'NEEDS_MORE_INFORMATION') AS needs_info
            FROM case_links
        """)).mappings().one()

    print("\n========== CASE LINK GENERATION ==========")
    print(f"FIR records scanned       : {len(firs)}")
    print(f"FIR pairs compared        : {compared}")
    print(f"New links inserted        : {inserted}")
    print(f"Existing links skipped    : {skipped_existing}")
    print(f"Below threshold           : {below_threshold}")

    print("\n========== DATABASE COUNTS ==========")
    print(f"Total links               : {counts['total_links']}")
    print(f"Pending                   : {counts['pending'] or 0}")
    print(f"Accepted                  : {counts['accepted'] or 0}")
    print(f"Rejected                  : {counts['rejected'] or 0}")
    print(f"Needs more information   : {counts['needs_info'] or 0}")

    print("\nCompleted. Existing FIR records were not modified.")


if __name__ == "__main__":
    main()
