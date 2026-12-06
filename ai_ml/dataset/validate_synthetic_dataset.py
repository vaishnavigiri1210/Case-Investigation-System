"""Final acceptance checks for the generated synthetic dataset.

Place at ai_ml/dataset/validate_synthetic_dataset.py and run from project root:
    python ai_ml/dataset/validate_synthetic_dataset.py
"""
from __future__ import annotations
import csv
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "ai_ml" / "dataset"
PAIR_MANIFEST = DATASET_DIR / "ground_truth_pairs.csv"
FIR_MANIFEST = DATASET_DIR / "fir_scenario_manifest.csv"
PREDICTIONS = DATASET_DIR / "pair_predictions.csv"
METADATA = ROOT / "ai_ml" / "models" / "saved_models" / "case_pair_model_metadata.json"
PREFIX = "SYN26-%"


def load_env():
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def read_csv(path: Path):
    if not path.exists():
        raise RuntimeError(f"Required manifest missing: {path}")
    with path.open("r", newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def main():
    load_env()
    url = os.getenv("DATABASE_URL")
    if not url or not url.startswith("mysql+"):
        raise RuntimeError("DATABASE_URL must be set to a MySQL SQLAlchemy URL in .env")
    pairs = read_csv(PAIR_MANIFEST)
    fir_rows = read_csv(FIR_MANIFEST)
    if len(pairs) != 2000:
        raise RuntimeError(f"Expected 2,000 labeled pairs, got {len(pairs)}")
    if len(fir_rows) != 800:
        raise RuntimeError(f"Expected 800 FIR scenario rows, got {len(fir_rows)}")

    pair_labels = Counter(row["ground_truth_label"] for row in pairs)
    pair_keys = [(int(row["fir_id_1"]), int(row["fir_id_2"])) for row in pairs]
    fir_ids = {int(row["fir_id"]) for row in fir_rows}
    fir_by_scenario = defaultdict(list)
    cohort_counts = Counter()
    special_counts = Counter()
    for row in fir_rows:
        fir_by_scenario[row["scenario_id"]].append(row)
        cohort_counts[row["scenario_type"]] += 1
        for tag in filter(None, row.get("special_tags", "").split(";")):
            special_counts[tag] += 1
    nonmatch_fir_ids = [int(row["fir_id"]) for row in fir_rows if row["scenario_type"] == "NON_MATCH"]

    engine = create_engine(url, pool_pre_ping=True, future=True)
    results = {}
    failures = []
    with engine.connect() as conn:
        results["fir_count"] = int(conn.execute(text("SELECT COUNT(*) FROM firs WHERE fir_number LIKE :p"), {"p": PREFIX}).scalar_one())
        station_rows = conn.execute(text("""SELECT s.station_code, COUNT(f.id) AS total
            FROM stations s LEFT JOIN firs f ON f.station_id=s.id AND f.fir_number LIKE :p
            WHERE s.station_code IN ('PUNE001','PUNE002','PUNE003','PUNE004','PUNE005','PUNE006')
            GROUP BY s.station_code ORDER BY s.station_code"""), {"p": PREFIX}).mappings().all()
        results["station_counts"] = {r["station_code"]: int(r["total"]) for r in station_rows}
        db_pairs = conn.execute(text("""SELECT cl.id, cl.fir_id_1, cl.fir_id_2, cl.review_status,
                cl.ml_score, cl.final_review_score, cl.ml_model_version, cl.explanation
            FROM case_links cl JOIN firs f1 ON f1.id=cl.fir_id_1 JOIN firs f2 ON f2.id=cl.fir_id_2
            WHERE f1.fir_number LIKE :p AND f2.fir_number LIKE :p"""), {"p": PREFIX}).mappings().all()
        results["case_link_count"] = len(db_pairs)
        db_pair_map = {(int(r["fir_id_1"]), int(r["fir_id_2"])): r for r in db_pairs}
        results["database_pairs_match_manifest"] = set(db_pair_map) == set(pair_keys)
        results["bad_pair_order_count"] = sum(1 for a, b in db_pair_map if a >= b)
        results["unscored_case_links"] = sum(1 for r in db_pairs if r["ml_score"] is None or r["final_review_score"] is None or not r["ml_model_version"])
        results["missing_prediction_explanation"] = 0
        import json
        for row in db_pairs:
            try:
                explanation = row["explanation"] if isinstance(row["explanation"], dict) else json.loads(row["explanation"] or "{}")
            except (TypeError, ValueError):
                explanation = {}
            if not isinstance(explanation, dict) or explanation.get("ml_prediction") not in {"STRONG", "PARTIAL", "NON_MATCH"}:
                results["missing_prediction_explanation"] += 1

        # Actual missing optional suspect fields (only SUSPECT associations are checked).
        results["actual_missing_attribute_firs"] = int(conn.execute(text("""SELECT COUNT(DISTINCT fp.fir_id)
            FROM fir_persons fp JOIN persons p ON p.id=fp.person_id JOIN firs f ON f.id=fp.fir_id
            WHERE f.fir_number LIKE :p AND fp.person_role='SUSPECT'
            AND (p.age IS NULL OR p.contact_number IS NULL OR p.address IS NULL OR p.identification_reference IS NULL)"""), {"p": PREFIX}).scalar_one())

        # Exact shared-vehicle and shared-evidence coverage is checked from actual DB relationships.
        results["actual_same_vehicle_firs"] = int(conn.execute(text("""SELECT COUNT(DISTINCT fv.fir_id)
            FROM fir_vehicles fv JOIN firs f ON f.id=fv.fir_id
            WHERE f.fir_number LIKE :p AND fv.vehicle_id IN
              (SELECT vehicle_id FROM fir_vehicles GROUP BY vehicle_id HAVING COUNT(DISTINCT fir_id)>1)"""), {"p": PREFIX}).scalar_one())
        results["actual_shared_evidence_firs"] = int(conn.execute(text("""SELECT COUNT(DISTINCT e.fir_id)
            FROM evidence e JOIN firs f ON f.id=e.fir_id
            WHERE f.fir_number LIKE :p AND e.file_hash IN
              (SELECT file_hash FROM evidence WHERE file_hash IS NOT NULL GROUP BY file_hash HAVING COUNT(DISTINCT fir_id)>1)"""), {"p": PREFIX}).scalar_one())

        # Check that each conflict group has different recorded suspect ages and vehicle colours.
        conflict_groups = [sid for sid, rows in fir_by_scenario.items() if any("CONFLICTING_ATTRIBUTES" in r.get("special_tags", "") for r in rows)]
        conflict_groups_valid = True
        for sid in conflict_groups:
            ids = [int(r["fir_id"]) for r in fir_by_scenario[sid]]
            id_list = ",".join(str(x) for x in ids)
            ages = conn.execute(text(f"""SELECT p.age FROM fir_persons fp JOIN persons p ON p.id=fp.person_id
                WHERE fp.person_role='SUSPECT' AND fp.fir_id IN ({id_list})""")).scalars().all()
            colors = conn.execute(text(f"""SELECT v.color FROM fir_vehicles fv JOIN vehicles v ON v.id=fv.vehicle_id
                WHERE fv.fir_id IN ({id_list})""")).scalars().all()
            if len(set(ages)) < 2 or len(set(colors)) < 2:
                conflict_groups_valid = False
        results["conflicting_groups_have_actual_differences"] = conflict_groups_valid

        # Duplicate-looking-name groups must contain separate person records with distinct IDs.
        duplicate_groups_valid = True
        duplicate_groups = [sid for sid, rows in fir_by_scenario.items() if any("DUPLICATE_LOOKING_NAME" in r.get("special_tags", "") for r in rows)]
        for sid in duplicate_groups:
            ids = [int(r["fir_id"]) for r in fir_by_scenario[sid]]
            id_list = ",".join(str(x) for x in ids)
            people = conn.execute(text(f"""SELECT p.id,p.full_name,p.identification_reference
                FROM fir_persons fp JOIN persons p ON p.id=fp.person_id
                WHERE fp.person_role='SUSPECT' AND fp.fir_id IN ({id_list})""")).mappings().all()
            if len(people) != 8 or len({r["full_name"] for r in people}) != 1 or len({r["id"] for r in people}) != 8 or len({r["identification_reference"] for r in people}) != 8:
                duplicate_groups_valid = False
        results["duplicate_name_groups_are_distinct_people"] = duplicate_groups_valid

        # Non-Match comparisons and non-match FIR entity edges must never be pre-accepted/verified.
        nonmatch_pairs = [(int(r["fir_id_1"]), int(r["fir_id_2"])) for r in pairs if r["ground_truth_label"] == "NON_MATCH"]
        results["nonmatch_accepted_links"] = sum(1 for pair in nonmatch_pairs if db_pair_map.get(pair, {}).get("review_status") == "ACCEPTED")
        nonmatch_list = ",".join(str(x) for x in nonmatch_fir_ids)
        results["verified_nonmatch_chain_links"] = int(conn.execute(text(f"""SELECT COUNT(*) FROM investigation_chain_links
            WHERE fir_id IN ({nonmatch_list}) AND review_status='VERIFIED'""")).scalar_one())

        # Foreign-key orphan checks for synthetic records.
        orphan_queries = {
            "orphan_firs": "SELECT COUNT(*) FROM firs f LEFT JOIN stations s ON s.id=f.station_id LEFT JOIN users u ON u.id=f.registered_by LEFT JOIN users a ON a.id=f.assigned_to LEFT JOIN users b ON b.id=f.assigned_by WHERE f.fir_number LIKE :p AND (s.id IS NULL OR u.id IS NULL OR (f.assigned_to IS NOT NULL AND a.id IS NULL) OR (f.assigned_by IS NOT NULL AND b.id IS NULL))",
            "orphan_fir_persons": "SELECT COUNT(*) FROM fir_persons fp JOIN firs f ON f.id=fp.fir_id LEFT JOIN persons p ON p.id=fp.person_id WHERE f.fir_number LIKE :p AND p.id IS NULL",
            "orphan_fir_vehicles": "SELECT COUNT(*) FROM fir_vehicles fv JOIN firs f ON f.id=fv.fir_id LEFT JOIN vehicles v ON v.id=fv.vehicle_id WHERE f.fir_number LIKE :p AND v.id IS NULL",
            "orphan_evidence": "SELECT COUNT(*) FROM evidence e JOIN firs f ON f.id=e.fir_id LEFT JOIN users u ON u.id=e.uploaded_by WHERE f.fir_number LIKE :p AND u.id IS NULL",
            "orphan_case_links": "SELECT COUNT(*) FROM case_links cl JOIN firs f ON f.id=cl.fir_id_1 LEFT JOIN firs f2 ON f2.id=cl.fir_id_2 WHERE f.fir_number LIKE :p AND f2.id IS NULL",
            "orphan_chain_links": "SELECT COUNT(*) FROM investigation_chain_links ic JOIN firs f ON f.id=ic.fir_id LEFT JOIN users u ON u.id=ic.created_by LEFT JOIN users r ON r.id=ic.reviewed_by WHERE f.fir_number LIKE :p AND ((ic.created_by IS NOT NULL AND u.id IS NULL) OR (ic.reviewed_by IS NOT NULL AND r.id IS NULL))",
            "orphan_events": "SELECT COUNT(*) FROM investigation_events ie JOIN firs f ON f.id=ie.fir_id LEFT JOIN users u ON u.id=ie.created_by WHERE f.fir_number LIKE :p AND ie.created_by IS NOT NULL AND u.id IS NULL",
            "orphan_tasks": "SELECT COUNT(*) FROM tasks t JOIN firs f ON f.id=t.related_fir_id LEFT JOIN stations s ON s.id=t.assigned_station_id LEFT JOIN users a ON a.id=t.assigned_to LEFT JOIN users c ON c.id=t.created_by LEFT JOIN case_links cl ON cl.id=t.related_case_link_id WHERE f.fir_number LIKE :p AND (s.id IS NULL OR c.id IS NULL OR (t.assigned_to IS NOT NULL AND a.id IS NULL) OR (t.related_case_link_id IS NOT NULL AND cl.id IS NULL))",
            "orphan_coordination": "SELECT COUNT(*) FROM coordination_requests cr JOIN firs f ON f.id=cr.fir_id LEFT JOIN stations fs ON fs.id=cr.from_station_id LEFT JOIN stations ts ON ts.id=cr.to_station_id LEFT JOIN users rq ON rq.id=cr.requested_by LEFT JOIN users rv ON rv.id=cr.reviewed_by LEFT JOIN evidence e ON e.id=cr.evidence_id WHERE f.fir_number LIKE :p AND (fs.id IS NULL OR ts.id IS NULL OR rq.id IS NULL OR (cr.reviewed_by IS NOT NULL AND rv.id IS NULL) OR (cr.evidence_id IS NOT NULL AND e.id IS NULL))",
            "orphan_coordination_audit": "SELECT COUNT(*) FROM coordination_audit_logs al JOIN coordination_requests cr ON cr.id=al.request_id JOIN firs f ON f.id=cr.fir_id LEFT JOIN users u ON u.id=al.performed_by WHERE f.fir_number LIKE :p AND u.id IS NULL",
        }
        for key, sql in orphan_queries.items():
            results[key] = int(conn.execute(text(sql), {"p": PREFIX}).scalar_one())
        results["case_links_has_ground_truth_column"] = bool(conn.execute(text("SHOW COLUMNS FROM case_links LIKE 'ground_truth_label'")).first())
    engine.dispose()

    expected_stations = {"PUNE001": 134, "PUNE002": 134, "PUNE003": 133, "PUNE004": 133, "PUNE005": 133, "PUNE006": 133}
    expected_special = {"MISSING_ATTRIBUTES": 120, "CONFLICTING_ATTRIBUTES": 64, "DUPLICATE_LOOKING_NAME": 40, "SAME_VEHICLE": 30, "SHARED_EVIDENCE_REFERENCE": 20}
    group_sizes_valid = len(fir_by_scenario) == 100 and all(len(rows) == 8 for rows in fir_by_scenario.values())
    checks = {
        "Exactly 800 FIRs": results["fir_count"] == 800 and len(fir_rows) == 800,
        "Six existing stations and exact station totals": results["station_counts"] == expected_stations,
        "Strong/Partial/Non-linking FIR cohorts 160/240/400": cohort_counts == Counter({"STRONG": 160, "PARTIAL": 240, "NON_MATCH": 400}),
        "All 100 scenario groups represented with 8 FIRs each": group_sizes_valid,
        "Exactly 2,000 unique labeled pair comparisons": results["case_link_count"] == 2000 and len(set(pair_keys)) == 2000 and results["database_pairs_match_manifest"] and {fir_id for pair in pair_keys for fir_id in pair} == fir_ids,
        "Pair labels 400/600/1,000": pair_labels == Counter({"STRONG": 400, "PARTIAL": 600, "NON_MATCH": 1000}),
        "Canonical pair ordering; no duplicates": results["bad_pair_order_count"] == 0 and all(a < b for a, b in pair_keys),
        "120 missing-attribute FIRs in manifest and DB": special_counts["MISSING_ATTRIBUTES"] == 120 and results["actual_missing_attribute_firs"] == 120,
        "64 conflicting-attribute FIRs with actual differences": special_counts["CONFLICTING_ATTRIBUTES"] == 64 and len(conflict_groups) == 8 and results["conflicting_groups_have_actual_differences"],
        "40 duplicate-looking names are distinct people": special_counts["DUPLICATE_LOOKING_NAME"] == 40 and len(duplicate_groups) == 5 and results["duplicate_name_groups_are_distinct_people"],
        "30 FIRs share actual vehicle records": special_counts["SAME_VEHICLE"] == 30 and results["actual_same_vehicle_firs"] == 30,
        "20 FIRs share actual evidence hashes": special_counts["SHARED_EVIDENCE_REFERENCE"] == 20 and results["actual_shared_evidence_firs"] == 20,
        "No Non-Match pair marked ACCEPTED": results["nonmatch_accepted_links"] == 0,
        "No Non-Match FIR graph edge marked VERIFIED": results["verified_nonmatch_chain_links"] == 0,
        "Ground truth remains separate from case_links": not results["case_links_has_ground_truth_column"],
        "All 2,000 pairs have actual DB model predictions": results["unscored_case_links"] == 0 and results["missing_prediction_explanation"] == 0,
        "No invalid foreign-key references": all(results[k] == 0 for k in ["orphan_firs", "orphan_fir_persons", "orphan_fir_vehicles", "orphan_evidence", "orphan_case_links", "orphan_chain_links", "orphan_events", "orphan_tasks", "orphan_coordination", "orphan_coordination_audit"]),
    }

    if not PREDICTIONS.exists() or not METADATA.exists():
        checks["Model prediction file and metadata exist"] = False
    else:
        predictions = read_csv(PREDICTIONS)
        import json
        metadata = json.loads(METADATA.read_text(encoding="utf-8"))
        checks["Model prediction file and metadata exist"] = len(predictions) == 2000 and metadata.get("dataset_size") == 2000 and metadata.get("test_records", 0) > 0

    print("\nPOLICE CASE INTELLIGENCE — SYNTHETIC DATASET ACCEPTANCE REPORT")
    print("=" * 72)
    for label, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}  {label}")
    print("\nFIR COHORTS:", dict(cohort_counts))
    print("PAIR LABELS:", dict(pair_labels))
    print("SPECIAL COVERAGE:", dict(special_counts))
    print("STATION TOTALS:", results["station_counts"])
    if not all(checks.values()):
        failed = [name for name, passed in checks.items() if not passed]
        raise SystemExit("Acceptance checks failed: " + "; ".join(failed))
    print("\nALL ACCEPTANCE CHECKS PASSED.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        raise
