"""Generate the Police Case Intelligence System's scenario-based synthetic dataset.

Place this file at: ai_ml/dataset/generate_synthetic_dataset.py
Run from the project root: python ai_ml/dataset/generate_synthetic_dataset.py

This script inserts only synthetic records marked SYN26-/SYNTHETIC_DATASET_V1.
It never creates stations or users and never stores ground-truth labels in case_links.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, time
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

try:
    from sqlalchemy import create_engine, text
except ImportError as exc:
    raise SystemExit("Missing dependency. Install SQLAlchemy and PyMySQL in your project venv.") from exc

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = Path(__file__).resolve().parent
EVIDENCE_DIR = ROOT / "backend" / "uploads" / "evidence" / "synthetic_dataset_v1"
MARKER = "[SYNTHETIC_DATASET_V1]"
FIR_PREFIX = "SYN26-"
SEED = 20261121

STATION_ROSTER = {
    "PUNE001": {"name": "Shivajinagar Police Station", "chief": "Sanjay Kulkarni", "investigators": ["Rahul Patil", "Vishal Pawar", "Manoj Shinde"], "areas": ["Shivajinagar", "Model Colony", "FC Road"], "lat": 18.5308, "lon": 73.8475},
    "PUNE002": {"name": "Kothrud Police Station", "chief": "Prakash Deshmukh", "investigators": ["Amit Deshmukh", "Kiran More", "Sagar Patil"], "areas": ["Kothrud", "Karve Nagar", "Paud Road"], "lat": 18.5074, "lon": 73.8077},
    "PUNE003": {"name": "Deccan Police Station", "chief": "Suresh Jadhav", "investigators": ["Nikhil More", "Prasad Shinde", "Kunal Pawar"], "areas": ["Deccan Gymkhana", "JM Road", "Erandwane"], "lat": 18.5167, "lon": 73.8410},
    "PUNE004": {"name": "Swargate Police Station", "chief": "Mahesh Chavan", "investigators": ["Akash Patil", "Omkar Kulkarni", "Rohan Desai"], "areas": ["Swargate", "Market Yard", "Gultekdi"], "lat": 18.5018, "lon": 73.8636},
    "PUNE005": {"name": "Hadapsar Police Station", "chief": "Vijay Kadam", "investigators": ["Aditya Joshi", "Sanket Gaikwad", "Tejas Bhosale"], "areas": ["Hadapsar", "Magarpatta", "Mundhwa"], "lat": 18.5089, "lon": 73.9260},
    "PUNE006": {"name": "Kondhwa Police Station", "chief": "Rajesh Mane", "investigators": ["Abhishek Salunkhe", "Siddharth Jagtap", "Yash Thakur"], "areas": ["Kondhwa", "NIBM Road", "Wanowrie"], "lat": 18.4635, "lon": 73.8910},
}
STATION_CODES = list(STATION_ROSTER)

# 100 named, scenario-based groups. Each group contains exactly eight FIRs.
STRONG_SCENARIOS = [
    ("Repeated two-wheeler theft with a shared suspect identity", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Shop break-ins linked by the same suspect and entry method", "BURGLARY", "Burglary"),
    ("Robbery reports linked by a shared vehicle and suspect", "ROBBERY", "Robbery"),
    ("Chain-snatching incidents with a common suspect identity", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Repeated thefts linked by a shared evidence fingerprint", "THEFT", "Property Theft"),
    ("Mobile thefts with the same suspect and operating pattern", "THEFT", "Mobile Theft"),
    ("Vehicle break-in reports linked by a common suspect", "BURGLARY", "Vehicle Break-in"),
    ("Store thefts with a common suspect identity", "THEFT", "Shop Theft"),
    ("Robbery incidents linked by distinctive modus operandi", "ROBBERY", "Robbery"),
    ("Repeated property theft with consistent identity clues", "THEFT", "Property Theft"),
    ("House break-ins linked through the same suspect record", "BURGLARY", "House Burglary"),
    ("Snatching incidents with matching person and location clues", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Commercial thefts linked by a common suspect identity", "THEFT", "Commercial Theft"),
    ("Vehicle theft pattern with consistent suspect and timing", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Robbery series with shared identity and evidence clues", "ROBBERY", "Robbery"),
    ("Repeated burglary reports with a shared person record", "BURGLARY", "Burglary"),
    ("Theft series linked by common identity and location clues", "THEFT", "Property Theft"),
    ("Chain-snatching series with shared identity and method", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Cyber account access incidents with shared suspect and evidence clues", "CYBER_CRIME", "Cyber Crime"),
    ("Multi-station property damage reports with multiple common clues", "PROPERTY_DAMAGE", "Property Damage"),
]
PARTIAL_SCENARIOS = [
    ("Vehicle clue is shared but suspect identity is incomplete", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Similar entry method with incomplete person information", "BURGLARY", "Burglary"),
    ("Repeated robbery pattern with a missing identity reference", "ROBBERY", "Robbery"),
    ("Alias similarity with no confirmed identity match", "THEFT", "Property Theft"),
    ("Evidence reference is shared but other clues are incomplete", "THEFT", "Property Theft"),
    ("Location and method are similar but dates are uncertain", "BURGLARY", "Burglary"),
    ("Vehicle type and colour match but registration is incomplete", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Common suspect name with insufficient identity evidence", "ASSAULT", "Assault"),
    ("Witness descriptions partially overlap", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Vehicle registration is similar but colour descriptions conflict", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Incident method is similar across different locations", "THEFT", "Property Theft"),
    ("Evidence title matches but file references differ", "CYBER_CRIME", "Cyber Crime"),
    ("Alias is repeated while contact information is unavailable", "ROBBERY", "Robbery"),
    ("Incident time pattern is similar but exact dates are unclear", "UPI_FRAUD", "Financial Fraud"),
    ("Person description overlaps but address is missing", "BURGLARY", "Burglary"),
    ("Vehicle registration is partially recorded", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Group activity pattern overlaps but one person is unidentified", "ROBBERY", "Robbery"),
    ("Location and method match but person evidence is weak", "THEFT", "Property Theft"),
    ("Evidence reference is repeated with conflicting descriptions", "BURGLARY", "Burglary"),
    ("Vehicle and incident pattern overlap without identity confirmation", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Suspect description is similar but age information conflicts", "THEFT", "Property Theft"),
    ("Property damage pattern repeats but vehicle details are absent", "PROPERTY_DAMAGE", "Property Damage"),
    ("Incident sequence resembles earlier reports but witness data is incomplete", "ROBBERY", "Robbery"),
    ("Same vehicle is reported in a subset of cross-station FIRs", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Shared evidence reference appears in only a subset of FIRs", "BURGLARY", "Burglary"),
    ("Missing-person reports contain incomplete but overlapping descriptions", "MISSING_PERSON", "Missing Person"),
    ("Common alias and partial vehicle description", "THEFT", "Property Theft"),
    ("Similar assault descriptions with conflicting incident dates", "ASSAULT", "Assault"),
    ("Several weak clues overlap but no decisive identifier exists", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Cross-station reports contain incomplete but overlapping clues", "THEFT", "Property Theft"),
]
NON_SCENARIOS = [
    ("Common name appears for people with different identity references", "THEFT", "Property Theft"),
    ("Common name appears with different ages and addresses", "ROBBERY", "Robbery"),
    ("Common name appears with unrelated contact details", "BURGLARY", "Burglary"),
    ("Common name appears in unrelated vehicle theft reports", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Same-looking names belong to different synthetic individuals", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Same vehicle type but different registration numbers", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Same vehicle colour but different owners and registrations", "THEFT", "Property Theft"),
    ("Same vehicle model appears in unrelated reports", "ROBBERY", "Robbery"),
    ("Similar vehicle descriptions with different identity clues", "BURGLARY", "Burglary"),
    ("Same brand and model but no shared vehicle identifier", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Same cyber-crime category but unrelated modus operandi", "CYBER_CRIME", "Cyber Crime"),
    ("Similar burglary category with different entry methods", "BURGLARY", "Burglary"),
    ("Assault reports share a category but no common entities", "ASSAULT", "Assault"),
    ("Theft reports concern different targets and suspects", "THEFT", "Property Theft"),
    ("Property-damage reports have unrelated people and evidence", "PROPERTY_DAMAGE", "Property Damage"),
    ("Same broad neighbourhood but unrelated incidents", "THEFT", "Property Theft"),
    ("Nearby streets appear in unrelated FIRs", "ROBBERY", "Robbery"),
    ("Same market area but different incident details", "BURGLARY", "Burglary"),
    ("Same public road appears in unrelated reports", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Same locality and date range but no shared missing-person identifiers", "MISSING_PERSON", "Missing Person"),
    ("Similar suspect descriptions but different identity references", "ROBBERY", "Robbery"),
    ("Similar age and gender but unrelated individuals", "BURGLARY", "Burglary"),
    ("Similar clothing descriptions with different persons", "THEFT", "Property Theft"),
    ("Same alias is used by unrelated synthetic people", "CHAIN_SNATCHING", "Chain Snatching"),
    ("Different people have similar physical descriptions", "ROBBERY", "Robbery"),
    ("Same time window but unrelated incident records", "THEFT", "Property Theft"),
    ("Incidents occur on the same weekday but are unrelated", "BURGLARY", "Burglary"),
    ("Similar time of day with different suspect and vehicle clues", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Same month but no common evidence or identity", "ROBBERY", "Robbery"),
    ("Similar date and time with unrelated people", "THEFT", "Property Theft"),
    ("Evidence titles are similar but hashes are different", "BURGLARY", "Burglary"),
    ("Evidence file names resemble each other but content differs", "CYBER_CRIME", "Cyber Crime"),
    ("Same evidence type but unrelated file fingerprints", "ROBBERY", "Robbery"),
    ("Similar CCTV description but different file hashes", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Generic document title appears in unrelated fraud cases", "FINANCIAL_FRAUD", "Financial Fraud"),
    ("Different suspects use similar vehicle models", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Same colour and vehicle type with different registrations", "THEFT", "Property Theft"),
    ("Same manufacturer but different vehicles and locations", "ROBBERY", "Robbery"),
    ("Similar vehicle descriptions but unrelated evidence", "BURGLARY", "Burglary"),
    ("Common two-wheeler model with no shared registration", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Common name and vehicle model create a misleading similarity", "THEFT", "Property Theft"),
    ("Similar locality and modus wording but different identities", "ROBBERY", "Robbery"),
    ("Same fraud category and time but different evidence", "FINANCIAL_FRAUD", "Financial Fraud"),
    ("Similar alias and vehicle colour but conflicting identifiers", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Common witness wording with no shared suspect or vehicle", "ASSAULT", "Assault"),
    ("Similar description text but different incident sequence", "ROBBERY", "Robbery"),
    ("Generic theft pattern creates a misleading text similarity", "THEFT", "Property Theft"),
    ("Similar names, nearby locations and different identity references", "MISSING_PERSON", "Missing Person"),
    ("Similar vehicle and evidence titles but no shared records", "VEHICLE_THEFT", "Vehicle Theft"),
    ("Multiple common clues are superficial and identifiers conflict", "PROPERTY_DAMAGE", "Property Damage"),
]

FIRST_NAMES = ["Rahul", "Amit", "Sanjay", "Vikas", "Nitin", "Rohit", "Kiran", "Sagar", "Akash", "Prasad", "Manoj", "Vijay", "Anil", "Ramesh", "Kunal", "Aditya", "Omkar", "Yash", "Abhishek", "Tejas"]
LAST_NAMES = ["Patil", "Shinde", "More", "Jadhav", "Pawar", "Deshmukh", "Kulkarni", "Gaikwad", "Chavan", "Mane", "Joshi", "Bhosale", "Salunkhe", "Jagtap", "Thakur", "Kadam"]
VEHICLES = [("Two Wheeler", "Honda", "Activa", "Black"), ("Two Wheeler", "Bajaj", "Pulsar", "Blue"), ("Two Wheeler", "TVS", "Apache", "White"), ("Car", "Maruti", "Swift", "Silver"), ("Car", "Hyundai", "i20", "Grey"), ("Car", "Tata", "Nexon", "Red"), ("Two Wheeler", "Hero", "Splendor", "Black")]
MO_METHODS = [
    "rear shutter lifted after closing hours",
    "window latch forced from a service lane",
    "duplicate key used at a side entrance",
    "victim distracted near a parking exit",
    "unattended ignition key used to take a vehicle",
    "phone snatched while the victim was walking",
    "lock bypassed with an improvised metal tool",
    "entry made through an unlocked rear door",
    "payment link sent through an impersonated account",
    "shop counter accessed during a crowded period",
    "vehicle approached from a narrow residential lane",
    "property removed through a shared building passage",
    "false delivery identity used at the entrance",
    "bag taken near a public transport boarding point",
    "storage room entered after a latch was damaged",
    "electronic account accessed using a deceptive message",
    "payment request sent from an impersonated digital profile",
    "unauthorized login attempted through a reused password",
    "argument escalated into a physical altercation near a public place",
    "property boundary damaged during an unrelated neighbourhood dispute",
    "missing person last seen near a public transport interchange",
    "false customer support identity used to request account details",
]


def load_env_file() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def get_engine(database_url: str | None = None):
    load_env_file()
    url = database_url or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL was not found in environment or project-root .env")
    if not url.startswith("mysql+"):
        raise RuntimeError("DATABASE_URL must be a MySQL SQLAlchemy URL, e.g. mysql+pymysql://...")
    return create_engine(url, pool_pre_ping=True, future=True)


def allocate_group_stations(cohort: str, group_count: int) -> list[list[str]]:
    counts = {
        "STRONG": [27, 27, 27, 27, 26, 26],
        "PARTIAL": [40, 40, 40, 40, 40, 40],
        "NON_MATCH": [67, 67, 66, 66, 67, 67],
    }[cohort]
    remaining = {}
    for code, count in zip(STATION_CODES, counts):
        if count < group_count:
            raise RuntimeError(f"Invalid station allocation for {cohort}/{code}")
        remaining[code] = count - group_count
    rng = random.Random(SEED + len(cohort))
    result = []
    for _ in range(group_count):
        group = STATION_CODES.copy()
        selected = []
        for _slot in range(2):
            candidates = [code for code in STATION_CODES if code not in selected and remaining[code] > 0]
            if not candidates:
                raise RuntimeError(f"Could not allocate two distinct extra stations for {cohort}")
            max_remaining = max(remaining[code] for code in candidates)
            best = [code for code in candidates if remaining[code] == max_remaining]
            chosen = rng.choice(best)
            selected.append(chosen)
            remaining[chosen] -= 1
        group.extend(selected)
        rng.shuffle(group)
        result.append(group)
    if any(remaining.values()):
        raise RuntimeError(f"Station allocation did not consume all quotas for {cohort}: {remaining}")
    flat = Counter(code for group in result for code in group)
    if [flat[c] for c in STATION_CODES] != counts:
        raise RuntimeError(f"Station allocation mismatch for {cohort}: {flat}")
    return result


def scenario_rows() -> list[dict[str, Any]]:
    rows = []
    for i, (description, incident_type, category) in enumerate(STRONG_SCENARIOS, 1):
        rows.append({"scenario_id": f"S{i:02d}", "cohort": "STRONG", "description": description, "incident_type": incident_type, "category": category})
    for i, (description, incident_type, category) in enumerate(PARTIAL_SCENARIOS, 1):
        rows.append({"scenario_id": f"P{i:02d}", "cohort": "PARTIAL", "description": description, "incident_type": incident_type, "category": category})
    for i, (description, incident_type, category) in enumerate(NON_SCENARIOS, 1):
        rows.append({"scenario_id": f"N{i:02d}", "cohort": "NON_MATCH", "description": description, "incident_type": incident_type, "category": category})
    if len(rows) != 100:
        raise RuntimeError(f"Expected 100 scenario definitions, found {len(rows)}")
    return rows


def get_station_users(conn) -> dict[str, dict[str, Any]]:
    rows = conn.execute(text("""
        SELECT s.id AS station_id, s.station_code, s.station_name,
               u.id AS user_id, u.full_name, u.role
        FROM stations s
        JOIN users u ON u.station_id = s.id
        WHERE s.station_code IN :codes AND u.is_active = 1
        ORDER BY s.station_code, u.id
    """.replace("IN :codes", "IN (" + ",".join(f"'{c}'" for c in STATION_CODES) + ")"))).mappings().all()
    by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_code[row["station_code"]].append(dict(row))
    result = {}
    for code, expected in STATION_ROSTER.items():
        station_rows = by_code.get(code, [])
        if not station_rows:
            raise RuntimeError(f"Station {code} not found. Existing six stations must already be seeded.")
        chiefs = [r for r in station_rows if r["role"] == "STATION_OFFICER" and r["full_name"].casefold() == expected["chief"].casefold()]
        if not chiefs:
            raise RuntimeError(f"Expected Chief Officer '{expected['chief']}' not found for {code}.")
        investigators = []
        for name in expected["investigators"]:
            found = [r for r in station_rows if r["role"] == "INVESTIGATOR" and r["full_name"].casefold() == name.casefold()]
            if not found:
                raise RuntimeError(f"Expected Investigation Officer '{name}' not found for {code}.")
            investigators.append(found[0])
        result[code] = {"station_id": int(station_rows[0]["station_id"]), "station_name": station_rows[0]["station_name"], "chief": chiefs[0], "investigators": investigators}
    return result


def insert_one(conn, sql: str, params: dict[str, Any]) -> int:
    return int(conn.execute(text(sql), params).lastrowid)


def person_name(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def make_person(conn, *, name: str, alias: str | None, age: int | None, gender: str, contact: str | None,
                address: str | None, identity: str | None, description: str) -> int:
    return insert_one(conn, """INSERT INTO persons
        (full_name, alias_name, age, gender, contact_number, email, address, identification_reference, description)
        VALUES (:name,:alias,:age,:gender,:contact,NULL,:address,:identity,:description)""",
        {"name": name, "alias": alias, "age": age, "gender": gender, "contact": contact,
         "address": address, "identity": identity, "description": description})


def make_vehicle(conn, registration: str, vehicle_type: str, brand: str, model: str, color: str, description: str) -> int:
    return insert_one(conn, """INSERT INTO vehicles
        (registration_number, vehicle_type, brand, model, color, description)
        VALUES (:registration,:vehicle_type,:brand,:model,:color,:description)""",
        {"registration": registration, "vehicle_type": vehicle_type, "brand": brand,
         "model": model, "color": color, "description": description})


def evidence_file_content(fir_number: str, scenario_id: str, shared_ref: str | None) -> bytes:
    if shared_ref:
        return f"SYNTHETIC TRAINING EVIDENCE\nREFERENCE={shared_ref}\nThis is a non-real placeholder document for academic testing only.\n".encode("utf-8")
    return (f"SYNTHETIC TRAINING EVIDENCE\nFIR={fir_number}\n"
            "This is a non-real placeholder document for academic testing only.\n").encode("utf-8")


def make_evidence(conn, fir_id: int, uploader_id: int, fir_number: str, scenario_id: str, shared_ref: str | None) -> tuple[int, str]:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    content = evidence_file_content(fir_number, scenario_id, shared_ref)
    file_hash = hashlib.sha256(content).hexdigest()
    stored = f"synthetic_{fir_number.lower()}.txt"
    path = EVIDENCE_DIR / stored
    path.write_bytes(content)
    relative_path = path.relative_to(ROOT).as_posix()
    evidence_id = insert_one(conn, """INSERT INTO evidence
        (fir_id, uploaded_by, evidence_title, evidence_type, original_filename, stored_filename,
         file_path, mime_type, file_size, file_hash, description)
        VALUES (:fir_id,:uploader,:title,'DOCUMENT',:original,:stored,:path,'text/plain',:size,:hash,:description)""",
        {"fir_id": fir_id, "uploader": uploader_id, "title": "Synthetic evidence document",
         "original": f"{fir_number}_evidence.txt", "stored": stored, "path": relative_path,
         "size": len(content), "hash": file_hash, "description": f"{MARKER} Fictional placeholder evidence; shared reference={shared_ref or 'NONE'}"})
    return evidence_id, file_hash


def choose_pairs(indices: list[int], count: int, rng: random.Random) -> list[tuple[int, int]]:
    from itertools import combinations
    pairs = list(combinations(indices, 2))
    rng.shuffle(pairs)
    return pairs[:count]


def ratio(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    return round(SequenceMatcher(None, a.casefold(), b.casefold()).ratio(), 4)


def token_jaccard(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    tokens_a = set(re.findall(r"[a-z0-9]+", a.casefold()))
    tokens_b = set(re.findall(r"[a-z0-9]+", b.casefold()))
    union = tokens_a | tokens_b
    return len(tokens_a & tokens_b) / len(union) if union else 0.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from math import asin, cos, radians, sin, sqrt
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    value = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 6371.0 * 2 * asin(sqrt(value))


def compare_pair(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    identity_match = 1.0 if a["suspect_id"] == b["suspect_id"] else 0.0
    identity_missing = not a.get("identity_ref") or not b.get("identity_ref")
    identity_conflict = 1.0 if (not identity_missing and a.get("identity_ref") != b.get("identity_ref")) else 0.0
    vehicle_match = 1.0 if a.get("vehicle_id") == b.get("vehicle_id") else 0.0
    reg_match = 1.0 if a.get("vehicle_registration") and a.get("vehicle_registration") == b.get("vehicle_registration") else 0.0
    color_conflict = 1.0 if reg_match and a.get("vehicle_color") != b.get("vehicle_color") else 0.0
    evidence_match = 1.0 if a.get("file_hash") == b.get("file_hash") else 0.0
    name_similarity = ratio(a.get("suspect_name"), b.get("suspect_name"))
    mo_similarity = token_jaccard(a.get("modus_operandi"), b.get("modus_operandi"))
    distance_km = haversine_km(float(a["latitude"]), float(a["longitude"]), float(b["latitude"]), float(b["longitude"]))
    location_similarity = max(0.0, min(1.0, 1.0 - distance_km / 20.0))
    day_gap = abs((a["incident_date"] - b["incident_date"]).total_seconds()) / 86400.0
    time_similarity = max(0.0, min(1.0, 1.0 - day_gap / 30.0))
    category_match = 1.0 if a["category"] == b["category"] else 0.0
    age_conflict = 1.0 if a.get("age") is not None and b.get("age") is not None and abs(a["age"] - b["age"]) >= 5 else 0.0
    missing_count = int(a.get("missing_count", 0)) + int(b.get("missing_count", 0))

    features = {
        "identity_match": identity_match,
        "identity_conflict": identity_conflict,
        "identity_missing": float(identity_missing),
        "vehicle_entity_match": vehicle_match,
        "vehicle_registration_match": reg_match,
        "vehicle_color_conflict": color_conflict,
        "evidence_hash_match": evidence_match,
        "modus_operandi_similarity": mo_similarity,
        "category_match": category_match,
        "location_similarity": location_similarity,
        "name_similarity": name_similarity,
        "age_conflict": age_conflict,
        "time_similarity": time_similarity,
        "missing_attribute_count": float(missing_count),
    }
    weights = {
        "identity_match": 0.35, "modus_operandi_similarity": 0.25, "category_match": 0.10,
        "location_similarity": 0.10, "name_similarity": 0.08, "time_similarity": 0.05,
        "vehicle_entity_match": 0.04, "evidence_hash_match": 0.03,
    }
    score = sum(weights[k] * features[k] for k in weights) / sum(weights.values())
    if identity_missing:
        # Unknown identity is excluded from the mathematical denominator, not treated as mismatch.
        score = (score * sum(weights.values())) / (sum(weights.values()) - weights["identity_match"])
    score = max(0.0, min(1.0, score))

    matched = []
    different = []
    missing = []
    if identity_match:
        matched.append("suspect_identity")
    elif identity_missing:
        missing.append("suspect_identity_reference")
    else:
        different.append("suspect_identity")
    if vehicle_match:
        matched.append("vehicle_record")
    elif reg_match:
        matched.append("vehicle_registration")
        if color_conflict:
            different.append("vehicle_colour")
    else:
        different.append("vehicle_registration")
    if evidence_match:
        matched.append("evidence_file_hash")
    else:
        different.append("evidence_file_hash")
    if mo_similarity >= 0.95:
        matched.append("modus_operandi")
    elif mo_similarity < 0.5:
        different.append("modus_operandi")
    if category_match:
        matched.append("crime_category")
    if a.get("age") is None or b.get("age") is None:
        missing.append("suspect_age")
    elif age_conflict:
        different.append("suspect_age")
    if a.get("contact_missing") or b.get("contact_missing"):
        missing.append("contact_number")
    if a.get("address_missing") or b.get("address_missing"):
        missing.append("address")
    return {"features": features, "math_score": round(score, 4),
            "matched": sorted(set(matched)), "different": sorted(set(different)), "missing": sorted(set(missing))}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 800 scenario-based synthetic FIRs and 2,000 pair comparisons.")
    parser.add_argument("--database-url", help="Optional SQLAlchemy MySQL URL; otherwise reads DATABASE_URL from .env")
    parser.add_argument("--reset", action="store_true", help="Delete only this script's SYN26-/SYNTHETIC_DATASET_V1 records before regenerating")
    args = parser.parse_args()

    rng = random.Random(SEED)
    scenarios = scenario_rows()
    engine = get_engine(args.database_url)
    pair_manifest: list[dict[str, Any]] = []
    fir_meta: dict[int, dict[str, Any]] = {}
    fir_ids_by_scenario: dict[str, list[int]] = {}
    pair_link_ids: dict[tuple[int, int], int] = {}
    station_users: dict[str, dict[str, Any]] = {}
    station_seq = Counter()
    investigator_seq = Counter()
    fir_count_by_cohort = Counter()
    station_count_by_cohort = defaultdict(Counter)
    special_counts = Counter()
    all_fir_ids: list[int] = []

    with engine.begin() as conn:
        db_name = conn.execute(text("SELECT DATABASE()")).scalar()
        if not db_name:
            raise RuntimeError("No MySQL database is selected in DATABASE_URL")
        station_users = get_station_users(conn)
        existing = conn.execute(text("SELECT COUNT(*) FROM firs WHERE fir_number LIKE :prefix"), {"prefix": f"{FIR_PREFIX}%"}).scalar_one()
        if existing and not args.reset:
            raise RuntimeError(f"Found {existing} existing {FIR_PREFIX} synthetic FIRs. Re-run with --reset to replace only this dataset.")
        if args.reset:
            if EVIDENCE_DIR.exists():
                for old_file in EVIDENCE_DIR.glob("synthetic_*.txt"):
                    old_file.unlink(missing_ok=True)
            synthetic_ids = conn.execute(text("SELECT id FROM firs WHERE fir_number LIKE :prefix"), {"prefix": f"{FIR_PREFIX}%"}).scalars().all()
            if synthetic_ids:
                conn.execute(text("DELETE FROM tasks WHERE related_fir_id IN :ids".replace("IN :ids", "IN (" + ",".join(str(int(x)) for x in synthetic_ids) + ")")))
                conn.execute(text("DELETE FROM audit_logs WHERE description LIKE :marker"), {"marker": f"{MARKER}%"})
                conn.execute(text("DELETE FROM firs WHERE fir_number LIKE :prefix"), {"prefix": f"{FIR_PREFIX}%"})
            conn.execute(text("DELETE FROM persons WHERE identification_reference LIKE 'SYN-PERSON-%' OR description LIKE :marker"), {"marker": f"{MARKER}%"})
            conn.execute(text("DELETE FROM vehicles WHERE description LIKE :marker"), {"marker": f"{MARKER}%"})
            conn.execute(text("DELETE FROM tasks WHERE task_description LIKE :marker"), {"marker": f"{MARKER}%"})

        station_allocations = {
            "STRONG": allocate_group_stations("STRONG", 20),
            "PARTIAL": allocate_group_stations("PARTIAL", 30),
            "NON_MATCH": allocate_group_stations("NON_MATCH", 50),
        }
        scenario_group_index = 0
        for scenario in scenarios:
            sid = scenario["scenario_id"]
            cohort = scenario["cohort"]
            if cohort == "STRONG":
                group_index = int(sid[1:]) - 1
            elif cohort == "PARTIAL":
                group_index = int(sid[1:]) - 1
            else:
                group_index = int(sid[1:]) - 1
            station_codes = station_allocations[cohort][group_index]
            group_firs: list[int] = []
            group_meta: list[dict[str, Any]] = []
            group_base_date = datetime(2026, 1, 5) + timedelta(days=(scenario_group_index * 3) % 300)
            shared_suspect_id = None
            shared_suspect_name = None
            shared_identity = None
            if cohort == "STRONG":
                shared_suspect_name = person_name(rng)
                shared_identity = f"SYN-PERSON-{hashlib.sha1(sid.encode()).hexdigest()[:10].upper()}"
                shared_suspect_id = make_person(conn, name=shared_suspect_name, alias=f"{shared_suspect_name.split()[0]}-Alias-{scenario_group_index + 1:03d}",
                    age=rng.randint(24, 48), gender="Male", contact=f"9{rng.randint(100000000,999999999)}",
                    address="Synthetic address, Pune", identity=shared_identity,
                    description=f"{MARKER} Shared synthetic suspect entity; not a real person.")
            shared_vehicle_id = None
            shared_vehicle_reg = None
            shared_vehicle_details = None
            if (cohort == "STRONG" and sid in {"S01", "S02", "S03"}) or (cohort == "PARTIAL" and sid == "P24"):
                shared_vehicle_details = VEHICLES[scenario_group_index % len(VEHICLES)]
                shared_vehicle_type, shared_vehicle_brand, shared_vehicle_model, shared_vehicle_color = shared_vehicle_details
                shared_vehicle_reg = f"MH12SYN{scenario_group_index + 1:03d}"
                shared_vehicle_id = make_vehicle(conn, shared_vehicle_reg, shared_vehicle_type, shared_vehicle_brand, shared_vehicle_model, shared_vehicle_color,
                    f"{MARKER} Shared synthetic vehicle entity; not a real vehicle.")

            for local_index, code in enumerate(station_codes):
                station = station_users[code]
                station_seq[code] += 1
                investigator = station["investigators"][investigator_seq[code] % 3]
                investigator_seq[code] += 1
                chief = station["chief"]
                area = STATION_ROSTER[code]["areas"][local_index % 3]
                incident_date = group_base_date + timedelta(days=local_index % 6, hours=8 + (local_index % 10))
                incident_time = time(8 + (local_index * 2) % 12, (local_index * 7) % 60)
                fir_number = f"{FIR_PREFIX}{code}-{station_seq[code]:04d}"
                priority = ["LOW", "MEDIUM", "HIGH", "CRITICAL"][(local_index + scenario_group_index) % 4]
                status_value = ["REGISTERED", "UNDER_INVESTIGATION", "PENDING", "SOLVED", "CLOSED"][(local_index + scenario_group_index) % 5]
                lat = STATION_ROSTER[code]["lat"] + ((local_index % 3) - 1) * 0.0012
                lon = STATION_ROSTER[code]["lon"] + ((local_index % 2) - 0.5) * 0.0014
                if cohort == "STRONG":
                    mo_text = f"{MO_METHODS[scenario_group_index % len(MO_METHODS)]}; repeated target selection and consistent approach sequence"
                elif cohort == "PARTIAL":
                    base_method = MO_METHODS[scenario_group_index % len(MO_METHODS)]
                    detail = ["witness noted a similar timing", "access route description is incomplete", "target item differs between reports"][local_index % 3]
                    mo_text = f"{base_method}; {detail}"
                else:
                    method_index = (scenario_group_index + local_index * 3) % len(MO_METHODS)
                    mo_text = MO_METHODS[method_index]
                title = f"{scenario['category']} - Synthetic incident {local_index + 1}"
                description = (f"{MARKER} Reported {scenario['category']} incident near {area}, Pune. "
                    f"Initial report describes: {mo_text}. This is a fictional academic record; "
                    "no real person, offence, evidence or police event is represented.")
                fir_id = insert_one(conn, """INSERT INTO firs
                    (fir_number,station_id,registered_by,assigned_to,assigned_by,assigned_at,title,description,
                     incident_type,crime_category,law_regime,incident_date,incident_time,incident_location,city,district,state,
                     latitude,longitude,modus_operandi,status,priority,remarks)
                    VALUES (:fir_number,:station_id,:registered_by,:assigned_to,:assigned_by,:assigned_at,:title,:description,
                     :incident_type,:crime_category,'BNS',:incident_date,:incident_time,:incident_location,'Pune','Pune','Maharashtra',
                     :latitude,:longitude,:modus_operandi,:status,:priority,:remarks)""",
                    {"fir_number": fir_number, "station_id": station["station_id"], "registered_by": investigator["user_id"],
                     "assigned_to": investigator["user_id"], "assigned_by": chief["user_id"], "assigned_at": incident_date + timedelta(days=1),
                     "title": title, "description": description, "incident_type": scenario["incident_type"],
                     "crime_category": scenario["category"], "incident_date": incident_date, "incident_time": incident_time,
                     "incident_location": f"{area}, Pune, Maharashtra", "latitude": round(lat, 7), "longitude": round(lon, 7),
                     "modus_operandi": mo_text, "status": status_value, "priority": priority,
                     "remarks": f"{MARKER} Fictional academic record; review required."})
                group_firs.append(fir_id)
                all_fir_ids.append(fir_id)
                fir_count_by_cohort[cohort] += 1
                station_count_by_cohort[cohort][code] += 1

                # Suspect entity rules: shared in Strong; unique in Partial/Non-Match.
                if cohort == "STRONG":
                    suspect_id = shared_suspect_id
                    suspect_name = shared_suspect_name
                    identity_ref = shared_identity
                    suspect_age = conn.execute(text("SELECT age FROM persons WHERE id=:id"), {"id": suspect_id}).scalar_one()
                    alias = f"{suspect_name.split()[0]}-Alias-{scenario_group_index + 1:03d}"
                    contact_missing = False
                    address_missing = False
                else:
                    if cohort == "NON_MATCH" and sid in {"N01", "N02", "N03", "N04", "N05"}:
                        suspect_name = "Rahul Patil"  # Same-looking name; each person has a different identity.
                    elif cohort == "PARTIAL":
                        base_name = person_name(rng)
                        suspect_name = base_name if local_index % 2 == 0 else base_name.split()[0] + " " + LAST_NAMES[(local_index + 3) % len(LAST_NAMES)]
                    else:
                        suspect_name = person_name(rng)
                    alias = f"{suspect_name.split()[0]}-Alias-{scenario_group_index + 1:03d}" if cohort == "PARTIAL" else None
                    suspect_age = rng.randint(21, 55)
                    identity_ref = f"SYN-PERSON-{hashlib.sha1(f'{sid}-{local_index}'.encode()).hexdigest()[:10].upper()}"
                    contact_missing = False
                    address_missing = False
                    if cohort == "PARTIAL" and 1 <= int(sid[1:]) <= 15:
                        # Exactly 15 groups x 8 FIRs = 120 FIRs with missing optional attributes.
                        missing_choice = local_index % 4
                        if missing_choice == 0:
                            identity_ref = None
                        elif missing_choice == 1:
                            contact_missing = True
                        elif missing_choice == 2:
                            address_missing = True
                        else:
                            suspect_age = None
                    if cohort == "PARTIAL" and 16 <= int(sid[1:]) <= 23:
                        # Exactly 8 groups x 8 FIRs = 64 FIRs with conflicting age/vehicle descriptions.
                        suspect_age = 22 + local_index * 4
                    suspect_id = make_person(conn, name=suspect_name, alias=alias, age=suspect_age,
                        gender="Male" if local_index % 2 == 0 else "Female",
                        contact=None if contact_missing else f"9{rng.randint(100000000,999999999)}",
                        address=None if address_missing else f"Synthetic {area} address, Pune",
                        identity=identity_ref,
                        description=f"{MARKER} Synthetic suspect description; not a real person.")

                conn.execute(text("INSERT INTO fir_persons (fir_id,person_id,person_role,remarks) VALUES (:fir,:person,'SUSPECT',:remarks)"),
                    {"fir": fir_id, "person": suspect_id, "remarks": f"{MARKER} Synthetic suspect association."})
                complainant_name = person_name(rng)
                complainant_id = make_person(conn, name=complainant_name, alias=None, age=rng.randint(20, 60),
                    gender="Male" if local_index % 2 == 0 else "Female", contact=f"9{rng.randint(100000000,999999999)}",
                    address=f"Synthetic complainant address, {area}, Pune", identity=f"SYN-COMP-{hashlib.sha1(fir_number.encode()).hexdigest()[:10].upper()}",
                    description=f"{MARKER} Synthetic complainant; not a real person.")
                conn.execute(text("INSERT INTO fir_persons (fir_id,person_id,person_role,remarks) VALUES (:fir,:person,'COMPLAINANT',:remarks)"),
                    {"fir": fir_id, "person": complainant_id, "remarks": f"{MARKER} Synthetic complainant association."})
                if local_index % 2 == 0:
                    witness_id = make_person(conn, name=person_name(rng), alias=None, age=rng.randint(22, 65), gender="Other",
                        contact=None, address=f"Synthetic witness address, {area}, Pune", identity=f"SYN-WIT-{hashlib.sha1(f'{fir_number}-W'.encode()).hexdigest()[:10].upper()}",
                        description=f"{MARKER} Synthetic witness; not a real person.")
                    conn.execute(text("INSERT INTO fir_persons (fir_id,person_id,person_role,remarks) VALUES (:fir,:person,'WITNESS',:remarks)"),
                        {"fir": fir_id, "person": witness_id, "remarks": f"{MARKER} Synthetic witness association."})

                # Vehicle entity rules and exact 30-FIR shared-vehicle coverage.
                vehicle_type, brand, model, color = VEHICLES[(local_index + scenario_group_index) % len(VEHICLES)]
                if shared_vehicle_id is not None and (cohort == "STRONG" or (cohort == "PARTIAL" and local_index < 6)):
                    vehicle_id = shared_vehicle_id
                    vehicle_registration = shared_vehicle_reg
                    vehicle_type, brand, model, vehicle_color = shared_vehicle_details
                    special_counts["same_vehicle_firs"] += 1
                elif cohort == "PARTIAL" and 16 <= int(sid[1:]) <= 23:
                    # Same registration but distinct vehicle records and conflicting colour reports.
                    vehicle_registration = f"MH12CF{scenario_group_index + 1:03d}"
                    vehicle_color = ["Black", "White", "Red", "Silver"][local_index % 4]
                    vehicle_id = make_vehicle(conn, vehicle_registration, vehicle_type, brand, model, vehicle_color,
                        f"{MARKER} Synthetic vehicle description; not a real vehicle.")
                else:
                    vehicle_registration = f"MH12{code[-1]}{station_seq[code]:05d}"
                    vehicle_color = color
                    vehicle_id = make_vehicle(conn, vehicle_registration, vehicle_type, brand, model, vehicle_color,
                        f"{MARKER} Unique synthetic vehicle; not a real vehicle.")
                conn.execute(text("INSERT INTO fir_vehicles (fir_id,vehicle_id,remarks) VALUES (:fir,:vehicle,:remarks)"),
                    {"fir": fir_id, "vehicle": vehicle_id, "remarks": f"{MARKER} Synthetic vehicle association; colour reported as {vehicle_color}."})

                # Exactly 20 FIRs share one evidence hash/reference: S04-S05 (16) + first 4 of P25.
                shared_evidence_ref = None
                if cohort == "STRONG" and sid in {"S04", "S05"}:
                    shared_evidence_ref = "EVD-SHARED-001"
                elif cohort == "PARTIAL" and sid == "P25" and local_index < 4:
                    shared_evidence_ref = "EVD-SHARED-001"
                if shared_evidence_ref:
                    special_counts["shared_evidence_firs"] += 1
                evidence_id, file_hash = make_evidence(conn, fir_id, investigator["user_id"], fir_number, sid, shared_evidence_ref)

                # Special-condition counters: 120 missing + 64 conflict + 40 duplicate-looking names.
                missing_count = int(identity_ref is None) + int(contact_missing) + int(address_missing) + int(suspect_age is None)
                if cohort == "PARTIAL" and 1 <= int(sid[1:]) <= 15:
                    special_counts["missing_attribute_firs"] += 1
                if cohort == "PARTIAL" and 16 <= int(sid[1:]) <= 23:
                    special_counts["conflicting_attribute_firs"] += 1
                if cohort == "NON_MATCH" and sid in {"N01", "N02", "N03", "N04", "N05"}:
                    special_counts["duplicate_looking_name_firs"] += 1

                fir_meta[fir_id] = {
                    "fir_id": fir_id, "fir_number": fir_number, "station_id": station["station_id"], "station_code": code,
                    "registered_by": investigator["user_id"], "assigned_to": investigator["user_id"], "chief_id": chief["user_id"],
                    "scenario_id": sid, "cohort": cohort, "description": scenario["description"], "category": scenario["category"],
                    "incident_type": scenario["incident_type"], "incident_date": incident_date, "incident_location": f"{area}, Pune",
                    "latitude": float(lat), "longitude": float(lon), "modus_operandi": mo_text,
                    "suspect_id": suspect_id, "suspect_name": suspect_name, "identity_ref": identity_ref, "age": suspect_age,
                    "contact_missing": contact_missing, "address_missing": address_missing, "missing_count": missing_count,
                    "vehicle_id": vehicle_id, "vehicle_registration": vehicle_registration, "vehicle_color": vehicle_color,
                    "evidence_id": evidence_id, "file_hash": file_hash, "mo_code": sid,
                }
                group_meta.append(fir_meta[fir_id])

                # Each FIR gets two investigation events.
                conn.execute(text("""INSERT INTO investigation_events (fir_id,event_type,title,description,event_date,created_by)
                    VALUES (:fir,'FIR_REGISTERED','Synthetic FIR registered',:description,:event_date,:actor)"""),
                    {"fir": fir_id, "description": f"{MARKER} Fictional FIR record registered for demonstration.", "event_date": incident_date + timedelta(days=1), "actor": investigator["user_id"]})
                conn.execute(text("""INSERT INTO investigation_events (fir_id,event_type,title,description,event_date,created_by)
                    VALUES (:fir,'INITIAL_REVIEW','Initial investigation review',:description,:event_date,:actor)"""),
                    {"fir": fir_id, "description": f"{MARKER} Initial review recorded; human verification required.", "event_date": incident_date + timedelta(days=3), "actor": investigator["user_id"]})

                # Factual FIR-to-entity graph edges. Only Strong cohort entity edges are pre-verified.
                review_status = "VERIFIED" if cohort == "STRONG" else "PENDING"
                for target_type, target_id, target_label, relation in [
                    ("PERSON", suspect_id, suspect_name, "SUSPECT_ASSOCIATED_WITH_FIR"),
                    ("VEHICLE", vehicle_id, vehicle_registration, "VEHICLE_REPORTED_IN_FIR"),
                    ("EVIDENCE", evidence_id, f"Evidence {evidence_id}", "EVIDENCE_ATTACHED_TO_FIR"),
                ]:
                    conn.execute(text("""INSERT INTO investigation_chain_links
                        (fir_id,source_type,source_id,source_label,target_type,target_id,target_label,relation_type,description,review_status,created_by,reviewed_by,reviewed_at,review_remarks)
                        VALUES (:fir,'FIR',:fir,:source_label,:target_type,:target_id,:target_label,:relation,:description,:status,:actor,:reviewer,:reviewed_at,:remarks)"""),
                        {"fir": fir_id, "source_label": fir_number, "target_type": target_type, "target_id": target_id,
                         "target_label": str(target_label), "relation": relation, "description": f"{MARKER} Synthetic entity association.",
                         "status": review_status, "actor": investigator["user_id"],
                         "reviewer": chief["user_id"] if review_status == "VERIFIED" else None,
                         "reviewed_at": incident_date + timedelta(days=4) if review_status == "VERIFIED" else None,
                         "remarks": "Synthetic scenario-grounded association; not a real investigation." if review_status == "VERIFIED" else None})

                # Audit row is explicitly marked synthetic.
                conn.execute(text("""INSERT INTO audit_logs (user_id,action,entity_type,entity_id,description,ip_address,user_agent)
                    VALUES (:user,'SYNTHETIC_FIR_CREATED','FIR',:entity,:description,'127.0.0.1','Synthetic Dataset Generator')"""),
                    {"user": investigator["user_id"], "entity": fir_id, "description": f"{MARKER} Created synthetic FIR {fir_number}."})

            fir_ids_by_scenario[sid] = group_firs
            scenario_group_index += 1

            # Create exactly 20 labeled comparisons from each 8-FIR group.
            pair_rng = random.Random(SEED + scenario_group_index * 101)
            for first_idx, second_idx in choose_pairs(list(range(8)), 20, pair_rng):
                first = group_meta[first_idx]
                second = group_meta[second_idx]
                first_id, second_id = sorted((first["fir_id"], second["fir_id"]))
                left = fir_meta[first_id]
                right = fir_meta[second_id]
                comparison = compare_pair(left, right)
                label = {"STRONG": "STRONG", "PARTIAL": "PARTIAL", "NON_MATCH": "NON_MATCH"}[cohort]
                explanation = {
                    "method": "weighted_discrete_similarity_v1",
                    "summary": "Synthetic candidate comparison; this score is a similarity measure, not proof of a relationship.",
                    "matched_clues": comparison["matched"],
                    "different_clues": comparison["different"],
                    "missing_clues": comparison["missing"],
                    "human_review_required": True,
                }
                link_id = insert_one(conn, """INSERT INTO case_links
                    (fir_id_1,fir_id_2,math_score,ml_score,final_review_score,matched_attributes,different_attributes,
                     missing_attributes,explanation,ml_model_version,review_status)
                    VALUES (:fir1,:fir2,:math_score,NULL,:final_score,:matched,:different,:missing,:explanation,NULL,'PENDING')""",
                    {"fir1": first_id, "fir2": second_id, "math_score": comparison["math_score"],
                     "final_score": comparison["math_score"], "matched": json.dumps(comparison["matched"]),
                     "different": json.dumps(comparison["different"]), "missing": json.dumps(comparison["missing"]),
                     "explanation": json.dumps(explanation)})
                pair_link_ids[(first_id, second_id)] = link_id
                pair_manifest.append({
                    "fir_id_1": first_id, "fir_id_2": second_id, "ground_truth_label": label,
                    "scenario_id": sid, "scenario_type": cohort,
                    "common_attributes": json.dumps(comparison["matched"]),
                    "different_attributes": json.dumps(comparison["different"]),
                    "missing_attributes": json.dumps(comparison["missing"]),
                    "expected_reason": scenario["description"],
                    **comparison["features"],
                })

        # Apply a small, explicitly simulated officer-review sample. No NON_MATCH is accepted.
        by_label = defaultdict(list)
        for row in pair_manifest:
            by_label[row["ground_truth_label"]].append(row)
        review_specs = [("STRONG", "ACCEPTED", 20), ("PARTIAL", "NEEDS_MORE_INFORMATION", 20), ("NON_MATCH", "REJECTED", 20)]
        for label, new_status, count in review_specs:
            for row in by_label[label][:count]:
                pair = (int(row["fir_id_1"]), int(row["fir_id_2"]))
                link_id = pair_link_ids[pair]
                reviewer = fir_meta[pair[0]]["chief_id"]
                conn.execute(text("UPDATE case_links SET review_status=:status,reviewed_by=:reviewer,reviewed_at=NOW(),review_remarks=:remarks WHERE id=:id"),
                    {"status": new_status, "reviewer": reviewer, "remarks": f"{MARKER} Simulated academic demo review; not a real police decision.", "id": link_id})
                conn.execute(text("""INSERT INTO case_link_reviews (case_link_id,previous_status,new_status,review_remarks,reviewed_by,reviewed_at)
                    VALUES (:link,'PENDING',:status,:remarks,:reviewer,NOW())"""),
                    {"link": link_id, "status": new_status, "remarks": f"{MARKER} Simulated officer workflow sample.", "reviewer": reviewer})

        # One task per FIR, linked to an existing candidate pair where available.
        first_pair_by_fir = {}
        for pair, link_id in pair_link_ids.items():
            first_pair_by_fir.setdefault(pair[0], link_id)
            first_pair_by_fir.setdefault(pair[1], link_id)
        for fir_id, meta in fir_meta.items():
            chief = meta["chief_id"]
            investigator = meta["assigned_to"]
            task_status = ["CREATED", "ASSIGNED", "IN_PROGRESS", "COMPLETED", "ON_HOLD"][(fir_id + SEED) % 5]
            completed_at = datetime(2026, 11, 20, 12, 0) if task_status == "COMPLETED" else None
            conn.execute(text("""INSERT INTO tasks
                (task_title,task_description,related_fir_id,related_case_link_id,assigned_station_id,assigned_to,created_by,priority,status,due_date,completed_at,completion_remarks)
                VALUES (:title,:description,:fir,:link,:station,:assignee,:creator,:priority,:status,:due,:completed,:remarks)"""),
                {"title": "Synthetic investigation follow-up",
                 "description": f"{MARKER} Review synthetic FIR clues and record a demonstration outcome.",
                 "fir": fir_id, "link": first_pair_by_fir.get(fir_id), "station": meta["station_id"],
                 "assignee": investigator, "creator": chief, "priority": "MEDIUM", "status": task_status,
                 "due": datetime(2026, 12, 15, 17, 0), "completed": completed_at,
                 "remarks": "Synthetic demo task completed." if completed_at else None})

        # 50 cross-station coordination requests, only from Strong/Partial groups.
        coordination_count = 0
        for scenario in scenarios:
            if scenario["cohort"] == "NON_MATCH":
                continue
            sid = scenario["scenario_id"]
            group_ids = fir_ids_by_scenario[sid]
            if coordination_count >= 50:
                break
            source_id = group_ids[0]
            source = fir_meta[source_id]
            target_id = next(fid for fid in group_ids if fir_meta[fid]["station_id"] != source["station_id"])
            target = fir_meta[target_id]
            request_type = ["REFERRAL", "EVIDENCE", "TRANSFER"][coordination_count % 3]
            status_value = ["PENDING", "APPROVED", "REJECTED", "COMPLETED"][coordination_count % 4]
            evidence_id = source["evidence_id"] if request_type == "EVIDENCE" else None
            request_id = insert_one(conn, """INSERT INTO coordination_requests
                (request_type,fir_id,evidence_id,from_station_id,to_station_id,requested_by,reviewed_by,request_message,decision_message,status,reviewed_at)
                VALUES (:type,:fir,:evidence,:from_station,:to_station,:requester,:reviewer,:message,:decision,:status,:reviewed_at)""",
                {"type": request_type, "fir": source_id, "evidence": evidence_id,
                 "from_station": source["station_id"], "to_station": target["station_id"],
                 "requester": source["assigned_to"], "reviewer": target["chief_id"] if status_value != "PENDING" else None,
                 "message": f"{MARKER} Synthetic cross-station {request_type.lower()} request for an academic demonstration.",
                 "decision": "Synthetic demo decision." if status_value != "PENDING" else None,
                 "status": status_value, "reviewed_at": datetime(2026, 11, 20, 12, 0) if status_value != "PENDING" else None})
            conn.execute(text("INSERT INTO coordination_audit_logs (request_id,action,performed_by,details) VALUES (:request,'REQUEST_CREATED',:actor,:details)"),
                {"request": request_id, "actor": source["assigned_to"], "details": f"{MARKER} Synthetic coordination request created."})
            if status_value != "PENDING":
                conn.execute(text("INSERT INTO coordination_audit_logs (request_id,action,performed_by,details) VALUES (:request,'REQUEST_REVIEWED',:actor,:details)"),
                    {"request": request_id, "actor": target["chief_id"], "details": f"{MARKER} Synthetic demo request decision: {status_value}."})
            coordination_count += 1

        # Validate database-side counts before commit.
        inserted_firs = conn.execute(text("SELECT COUNT(*) FROM firs WHERE fir_number LIKE :prefix"), {"prefix": f"{FIR_PREFIX}%"}).scalar_one()
        inserted_pairs = conn.execute(text("SELECT COUNT(*) FROM case_links cl JOIN firs f1 ON f1.id=cl.fir_id_1 JOIN firs f2 ON f2.id=cl.fir_id_2 WHERE f1.fir_number LIKE :prefix AND f2.fir_number LIKE :prefix"), {"prefix": f"{FIR_PREFIX}%"}).scalar_one()
        if inserted_firs != 800 or inserted_pairs != 2000:
            raise RuntimeError(f"Validation failed before commit: FIRs={inserted_firs}, pairs={inserted_pairs}")
        if len(pair_manifest) != 2000:
            raise RuntimeError(f"Expected 2,000 pair labels, got {len(pair_manifest)}")
        if Counter(r["ground_truth_label"] for r in pair_manifest) != {"STRONG": 400, "PARTIAL": 600, "NON_MATCH": 1000}:
            raise RuntimeError("Pair label distribution did not match 400/600/1000")
        pair_keys = [(int(r["fir_id_1"]), int(r["fir_id_2"])) for r in pair_manifest]
        if len(set(pair_keys)) != 2000 or any(a >= b for a, b in pair_keys):
            raise RuntimeError("Duplicate pair or non-canonical FIR pair ordering detected")
        compared_fir_ids = {fir_id for pair in pair_keys for fir_id in pair}
        if compared_fir_ids != set(all_fir_ids):
            raise RuntimeError("Every generated FIR must appear in at least one labeled pair comparison")
        expected_station_totals = {"PUNE001": 134, "PUNE002": 134, "PUNE003": 133, "PUNE004": 133, "PUNE005": 133, "PUNE006": 133}
        actual_station_totals = {code: sum(station_count_by_cohort[c][code] for c in ["STRONG", "PARTIAL", "NON_MATCH"]) for code in STATION_CODES}
        if actual_station_totals != expected_station_totals:
            raise RuntimeError(f"Station-wise FIR distribution mismatch: {actual_station_totals}")
        if len(fir_ids_by_scenario) != 100 or any(len(ids) != 8 for ids in fir_ids_by_scenario.values()):
            raise RuntimeError("Not all 100 scenario groups contain exactly 8 FIRs")
        for row in pair_manifest:
            if row["ground_truth_label"] == "NON_MATCH":
                link_id = pair_link_ids[(int(row["fir_id_1"]), int(row["fir_id_2"]))]
                status_value = conn.execute(text("SELECT review_status FROM case_links WHERE id=:id"), {"id": link_id}).scalar_one()
                if status_value == "ACCEPTED":
                    raise RuntimeError("A NON_MATCH pair was incorrectly marked ACCEPTED")
        if special_counts != Counter({"missing_attribute_firs": 120, "conflicting_attribute_firs": 64,
                                      "duplicate_looking_name_firs": 40, "same_vehicle_firs": 30,
                                      "shared_evidence_firs": 20}):
            raise RuntimeError(f"Special coverage validation failed: {special_counts}")

        # Write manifests before the transaction commits; final file is replaced only after success.
        DATASET_DIR.mkdir(parents=True, exist_ok=True)
        manifest_tmp = DATASET_DIR / "ground_truth_pairs.csv.tmp"
        fieldnames = list(pair_manifest[0].keys()) + ["split"]
        with manifest_tmp.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            for row in pair_manifest:
                writer.writerow({**row, "split": "UNASSIGNED"})
        # Build a separate FIR-level scenario manifest; cohort labels are not written to FIR rows.
        vehicle_usage = Counter(meta["vehicle_id"] for meta in fir_meta.values())
        evidence_usage = Counter(meta["file_hash"] for meta in fir_meta.values())
        fir_manifest_rows = []
        for meta in fir_meta.values():
            sid = meta["scenario_id"]
            tags = []
            if meta["cohort"] == "PARTIAL" and 1 <= int(sid[1:]) <= 15:
                tags.append("MISSING_ATTRIBUTES")
            if meta["cohort"] == "PARTIAL" and 16 <= int(sid[1:]) <= 23:
                tags.append("CONFLICTING_ATTRIBUTES")
            if meta["cohort"] == "NON_MATCH" and sid in {"N01", "N02", "N03", "N04", "N05"}:
                tags.append("DUPLICATE_LOOKING_NAME")
            if vehicle_usage[meta["vehicle_id"]] > 1:
                tags.append("SAME_VEHICLE")
            if evidence_usage[meta["file_hash"]] > 1:
                tags.append("SHARED_EVIDENCE_REFERENCE")
            fir_manifest_rows.append({
                "fir_id": meta["fir_id"], "fir_number": meta["fir_number"],
                "station_code": meta["station_code"], "scenario_id": sid,
                "scenario_type": meta["cohort"], "special_tags": ";".join(tags),
            })
        fir_manifest_tmp = DATASET_DIR / "fir_scenario_manifest.csv.tmp"
        with fir_manifest_tmp.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=list(fir_manifest_rows[0].keys()))
            writer.writeheader()
            writer.writerows(fir_manifest_rows)

        summary = {
            "dataset_version": "SYNTHETIC_DATASET_V1",
            "database_name": str(db_name), "seed": SEED,
            "fir_count": 800, "pair_count": 2000,
            "fir_cohorts": {"STRONG": 160, "PARTIAL": 240, "NON_MATCH": 400},
            "pair_labels": {"STRONG": 400, "PARTIAL": 600, "NON_MATCH": 1000},
            "station_fir_counts": {code: sum(station_count_by_cohort[c][code] for c in station_count_by_cohort) for code in STATION_CODES},
            "station_cohort_counts": {cohort: dict(station_count_by_cohort[cohort]) for cohort in ["STRONG", "PARTIAL", "NON_MATCH"]},
            "scenario_groups": {"STRONG": 20, "PARTIAL": 30, "NON_MATCH": 50, "total": 100},
            "special_coverage": dict(special_counts),
            "coordination_requests": coordination_count,
            "synthetic_evidence_directory": EVIDENCE_DIR.relative_to(ROOT).as_posix(),
            "ground_truth_location": "ai_ml/dataset/ground_truth_pairs.csv",
            "fir_scenario_manifest_location": "ai_ml/dataset/fir_scenario_manifest.csv",
            "notice": "All records are fictional academic synthetic data; not real police records or evidence.",
        }
        summary_tmp = DATASET_DIR / "dataset_manifest.json.tmp"
        summary_tmp.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    (DATASET_DIR / "ground_truth_pairs.csv.tmp").replace(DATASET_DIR / "ground_truth_pairs.csv")
    (DATASET_DIR / "fir_scenario_manifest.csv.tmp").replace(DATASET_DIR / "fir_scenario_manifest.csv")
    (DATASET_DIR / "dataset_manifest.json.tmp").replace(DATASET_DIR / "dataset_manifest.json")
    engine.dispose()
    print("\nSYNTHETIC DATASET GENERATED SUCCESSFULLY")
    print("FIRs: 800 | Pair comparisons: 2,000 | Scenario groups: 100")
    print("Pair labels: STRONG=400, PARTIAL=600, NON_MATCH=1,000")
    print("Special coverage: missing=120, conflicts=64, duplicate names=40, shared vehicles=30, shared evidence=20")
    print("Next: python ai_ml/training/train_synthetic_pair_model.py")
    print("Ground truth is in ai_ml/dataset/ground_truth_pairs.csv, not in case_links.review_status.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"DATASET GENERATION FAILED: {exc}", file=sys.stderr)
        raise
