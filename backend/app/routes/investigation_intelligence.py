
from __future__ import annotations

import json
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user
from backend.app.security.data_scope import visible_fir_query

from backend.app.models.user import User
from backend.app.models.fir import (
    FIR,
    Person,
    FIRPerson,
    Vehicle,
    FIRVehicle,
)
from backend.app.models.evidence import Evidence
from backend.app.models.task import Task
from backend.app.models.investigation_intelligence import (
    InvestigationChainLink,
    InvestigationEvent,
)


router = APIRouter(
    prefix="/api/investigation-intelligence",
    tags=["Investigation Intelligence"],
)


# =========================================================
# COMMON HELPERS
# =========================================================

def get_role(user):
    role = getattr(user, "role", "")
    return str(getattr(role, "value", role)).upper()


def normalise_status(value):
    return str(getattr(value, "value", value)).upper()


def visible_firs(db: Session, user: User):
    return visible_fir_query(db, user)


def get_visible_fir(db: Session, user: User, fir_id: int):
    fir = (
        visible_firs(db, user)
        .filter(FIR.id == fir_id)
        .first()
    )

    if not fir:
        raise HTTPException(
            status_code=404,
            detail="FIR not found or access denied.",
        )

    return fir


def normalise(value):
    if value is None:
        return ""

    value = str(value).lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)

    return re.sub(r"\s+", " ", value)


def tokens(value):
    ignored = {
        "the", "and", "for", "with", "from",
        "near", "was", "were", "has", "had",
        "have", "this", "that", "unknown",
    }

    return {
        word
        for word in normalise(value).split()
        if len(word) > 2 and word not in ignored
    }


def jaccard(a, b):
    left = tokens(a)
    right = tokens(b)

    if not left or not right:
        return None

    union = left | right

    if not union:
        return None

    return len(left & right) / len(union)


def date_score(a, b):
    if not a or not b:
        return None

    if isinstance(a, datetime):
        a = a.date()

    if isinstance(b, datetime):
        b = b.date()

    days = abs((a - b).days)

    if days <= 1:
        return 1.0
    if days <= 7:
        return 0.85
    if days <= 30:
        return 0.65
    if days <= 90:
        return 0.35
    if days <= 180:
        return 0.15

    return 0.0


def as_iso(value):
    return value.isoformat() if value else None


def fir_payload(fir):
    station = getattr(fir, "station", None)

    return {
        "id": fir.id,
        "fir_number": fir.fir_number,
        "title": fir.title,
        "incident_type": fir.incident_type,
        "crime_category": fir.crime_category,
        "incident_date": as_iso(fir.incident_date),
        "incident_location": fir.incident_location,
        "city": fir.city,
        "district": fir.district,
        "state": fir.state,
        "status": fir.status,
        "station_id": fir.station_id,
        "station_name": (
            getattr(station, "station_name", None)
            if station else None
        ),
    }


def person_ids(db: Session, fir_id: int):
    rows = (
        db.query(FIRPerson.person_id)
        .filter(FIRPerson.fir_id == fir_id)
        .all()
    )

    return {
        row[0]
        for row in rows
        if row[0] is not None
    }


def vehicle_ids(db: Session, fir_id: int):
    rows = (
        db.query(FIRVehicle.vehicle_id)
        .filter(FIRVehicle.fir_id == fir_id)
        .all()
    )

    return {
        row[0]
        for row in rows
        if row[0] is not None
    }


def people_for_fir(db: Session, fir_id: int):
    rows = (
        db.query(FIRPerson, Person)
        .join(Person, Person.id == FIRPerson.person_id)
        .filter(FIRPerson.fir_id == fir_id)
        .all()
    )

    return [
        {
            "id": person.id,
            "name": person.full_name or f"Person {person.id}",
            "role": link.person_role,
        }
        for link, person in rows
    ]


def vehicles_for_fir(db: Session, fir_id: int):
    rows = (
        db.query(FIRVehicle, Vehicle)
        .join(Vehicle, Vehicle.id == FIRVehicle.vehicle_id)
        .filter(FIRVehicle.fir_id == fir_id)
        .all()
    )

    return [
        {
            "id": vehicle.id,
            "registration_number": (
                vehicle.registration_number
                or f"Vehicle {vehicle.id}"
            ),
        }
        for link, vehicle in rows
    ]


def parse_description(value):
    if not value:
        return {}

    try:
        parsed = json.loads(value)

        return parsed if isinstance(parsed, dict) else {}

    except (ValueError, TypeError):
        return {}


# =========================================================
# SIMILARITY ENGINE
# =========================================================

def calculate_match(
    db: Session,
    source: FIR,
    candidate: FIR,
):
    source_people = person_ids(db, source.id)
    candidate_people = person_ids(db, candidate.id)

    source_vehicles = vehicle_ids(db, source.id)
    candidate_vehicles = vehicle_ids(db, candidate.id)

    shared_people = source_people & candidate_people
    shared_vehicles = source_vehicles & candidate_vehicles

    features = []

    def add(name, score, weight, reason):
        if score is None:
            return

        features.append({
            "name": name,
            "score": float(score),
            "weight": float(weight),
            "reason": reason,
        })

    # Shared person
    add(
        "Shared person",
        (
            1.0 if shared_people else 0.0
        ) if source_people and candidate_people else None,
        0.30,
        (
            f"{len(shared_people)} common person record(s)"
            if shared_people
            else "No common person record"
        ),
    )

    # Shared vehicle
    add(
        "Shared vehicle",
        (
            1.0 if shared_vehicles else 0.0
        ) if source_vehicles and candidate_vehicles else None,
        0.25,
        (
            f"{len(shared_vehicles)} common vehicle record(s)"
            if shared_vehicles
            else "No common vehicle record"
        ),
    )

    # Incident type
    a = normalise(source.incident_type)
    b = normalise(candidate.incident_type)

    add(
        "Incident type",
        (1.0 if a == b else 0.0) if a and b else None,
        0.10,
        "Incident type comparison",
    )

    # Crime category
    a = normalise(source.crime_category)
    b = normalise(candidate.crime_category)

    add(
        "Crime category",
        (1.0 if a == b else 0.0) if a and b else None,
        0.10,
        "Crime category comparison",
    )

    # Location similarity
    location_a = " ".join(filter(None, [
        source.incident_location,
        source.city,
        source.district,
    ]))

    location_b = " ".join(filter(None, [
        candidate.incident_location,
        candidate.city,
        candidate.district,
    ]))

    add(
        "Location similarity",
        jaccard(location_a, location_b),
        0.10,
        "Location text similarity",
    )

    # Modus operandi
    add(
        "Modus operandi",
        jaccard(
            source.modus_operandi,
            candidate.modus_operandi,
        ),
        0.10,
        "Modus operandi text similarity",
    )

    # Incident date
    add(
        "Incident date",
        date_score(
            source.incident_date,
            candidate.incident_date,
        ),
        0.05,
        "Incident date proximity",
    )

    total_weight = sum(
        feature["weight"]
        for feature in features
    )

    if total_weight <= 0:
        score = 0.0
    else:
        score = (
            sum(
                feature["score"] * feature["weight"]
                for feature in features
            ) / total_weight
        ) * 100

    positive_features = [
        feature
        for feature in features
        if feature["score"] > 0
    ]

    eligible = (
        bool(shared_people)
        or bool(shared_vehicles)
        or (
            score >= 35
            and len(positive_features) >= 2
        )
    )

    reasons = []

    if shared_people:
        reasons.append(
            f"{len(shared_people)} shared person record(s)"
        )

    if shared_vehicles:
        reasons.append(
            f"{len(shared_vehicles)} shared vehicle record(s)"
        )

    reasons.extend(
        feature["name"]
        for feature in positive_features
        if feature["name"] not in {
            "Shared person",
            "Shared vehicle",
        }
    )

    return {
        "score": round(score, 2),
        "eligible": eligible,
        "reasons": reasons,
        "features": features,
    }


# =========================================================
# ACCESSIBLE FIR LIST
# =========================================================

@router.get("/firs")
def list_accessible_firs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    records = (
        visible_firs(db, current_user)
        .order_by(FIR.created_at.desc())
        .all()
    )

    return {
        "total": len(records),
        "items": [
            fir_payload(fir)
            for fir in records
        ],
    }


# =========================================================
# AUTOMATIC INVESTIGATION CHAIN BUILDER
# =========================================================


@router.post("/chain/build/{fir_id}")
def build_automatic_chain(
    fir_id: int,
    min_score: float = Query(
        default=35,
        ge=0,
        le=100,
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    source = get_visible_fir(
        db,
        current_user,
        fir_id,
    )

    candidates = (
        visible_firs(db, current_user)
        .filter(FIR.id != source.id)
        .order_by(FIR.created_at.desc())
        .limit(1000)
        .all()
    )

    existing = (
        db.query(InvestigationChainLink)
        .filter(
            InvestigationChainLink.fir_id == source.id,
            InvestigationChainLink.source_type == "FIR",
            InvestigationChainLink.source_id == source.id,
            InvestigationChainLink.target_type == "FIR",
            InvestigationChainLink.relation_type == "AUTO_MATCH",
        )
        .all()
    )

    existing_by_target = {
        str(link.target_id): link
        for link in existing
    }

    matched_ids = set()
    created = 0
    updated = 0

    try:
        for candidate in candidates:

            result = calculate_match(
                db,
                source,
                candidate,
            )

            if (
                not result["eligible"]
                or result["score"] < min_score
            ):
                continue

            target_key = str(candidate.id)
            matched_ids.add(target_key)

            description = json.dumps({
                "score": result["score"],
                "reasons": result["reasons"],
                "features": result["features"],
            })

            link = existing_by_target.get(target_key)

            if link:

                # Never overwrite officer-reviewed decisions.
                if normalise_status(link.review_status) != "PENDING":
                    continue

                link.description = description
                link.source_label = source.fir_number
                link.target_label = candidate.fir_number

                updated += 1

            else:

                link = InvestigationChainLink(
                    fir_id=source.id,
                    source_type="FIR",
                    source_id=source.id,
                    source_label=source.fir_number,
                    target_type="FIR",
                    target_id=candidate.id,
                    target_label=candidate.fir_number,
                    relation_type="AUTO_MATCH",
                    description=description,
                    review_status="PENDING",
                    created_by=current_user.id,
                )

                db.add(link)
                created += 1

        # Remove stale PENDING suggestions only.
        for link in existing:

            if (
                normalise_status(link.review_status) == "PENDING"
                and str(link.target_id) not in matched_ids
            ):
                db.delete(link)

        db.commit()

    except Exception:
        db.rollback()
        raise

    # -----------------------------------------------------
    # RETURN ACTUAL PENDING CANDIDATES TO FRONTEND
    # -----------------------------------------------------

    pending_links = (
        db.query(InvestigationChainLink)
        .filter(
            InvestigationChainLink.fir_id == source.id,
            InvestigationChainLink.source_type == "FIR",
            InvestigationChainLink.source_id == source.id,
            InvestigationChainLink.target_type == "FIR",
            InvestigationChainLink.relation_type == "AUTO_MATCH",
        )
        .all()
    )

    pending_links = [
        link
        for link in pending_links
        if normalise_status(link.review_status) == "PENDING"
    ]

    target_ids = {
        int(link.target_id)
        for link in pending_links
        if str(link.target_id).isdigit()
    }

    target_firs = []

    if target_ids:
        target_firs = (
            visible_firs(db, current_user)
            .filter(FIR.id.in_(target_ids))
            .all()
        )

    target_map = {
        fir.id: fir
        for fir in target_firs
    }

    suggestions = []

    for link in pending_links:

        try:
            target_id = int(link.target_id)
        except (ValueError, TypeError):
            continue

        target = target_map.get(target_id)

        if not target:
            continue

        details = parse_description(link.description)

        reasons = details.get("reasons", [])

        suggestions.append({
            "link_id": link.id,
            "target_fir_id": target.id,
            "target_fir_number": target.fir_number,
            "target_title": target.title,
            "score": float(details.get("score") or 0),
            "review_status": "PENDING",
            "description": (
                "; ".join(reasons)
                if reasons
                else "Automatic investigation match"
            ),
            "reasons": reasons,
            "features": details.get("features", []),
        })

    return {
        "message": "Automatic matching completed.",
        "source_fir_id": source.id,
        "created": created,
        "updated": updated,
        "candidate_count": len(suggestions),
        "review_required": True,
        "suggestions": suggestions,
    }

# =========================================================
# GRAPH DATA
# Selected FIR + directly connected FIRs + their entities.
# No unrelated FIRs are returned.
# =========================================================


@router.get("/chain/graph/{fir_id}")
def get_chain_graph(
    fir_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    selected = get_visible_fir(
        db,
        current_user,
        fir_id,
    )

    nodes = {}
    edges = []

    def add_node(node_id, label, node_type, data=None):
        nodes[node_id] = {
            "data": {
                "id": node_id,
                "label": label,
                "type": node_type,
                **(data or {}),
            }
        }

    def add_fir_entities(fir):
        fir_node = f"fir-{fir.id}"

        # PERSON NODES
        for person in people_for_fir(db, fir.id):
            person_node = f"person-{person['id']}"

            add_node(
                person_node,
                person["name"],
                "PERSON",
                {"person_id": person["id"]},
            )

            edges.append({
                "data": {
                    "id": f"person-edge-{fir.id}-{person['id']}",
                    "source": fir_node,
                    "target": person_node,
                    "label": person["role"] or "PERSON",
                }
            })

        # VEHICLE NODES
        for vehicle in vehicles_for_fir(db, fir.id):
            vehicle_node = f"vehicle-{vehicle['id']}"

            add_node(
                vehicle_node,
                vehicle["registration_number"],
                "VEHICLE",
                {"vehicle_id": vehicle["id"]},
            )

            edges.append({
                "data": {
                    "id": f"vehicle-edge-{fir.id}-{vehicle['id']}",
                    "source": fir_node,
                    "target": vehicle_node,
                    "label": "VEHICLE",
                }
            })

        # EVIDENCE NODES
        evidence_records = (
            db.query(Evidence)
            .filter(Evidence.fir_id == fir.id)
            .all()
        )

        for evidence in evidence_records:

            evidence_node = f"evidence-{evidence.id}"

            add_node(
                evidence_node,
                evidence.evidence_title or f"Evidence {evidence.id}",
                "EVIDENCE",
                {
                    "evidence_id": evidence.id,
                    "evidence_type": evidence.evidence_type,
                },
            )

            edges.append({
                "data": {
                    "id": f"evidence-edge-{fir.id}-{evidence.id}",
                    "source": fir_node,
                    "target": evidence_node,
                    "label": evidence.evidence_type or "EVIDENCE",
                }
            })


    # -----------------------------------------------------
    # STEP 1: ALWAYS ADD SELECTED FIR FIRST
    # -----------------------------------------------------

    selected_node = f"fir-{selected.id}"

    add_node(
        selected_node,
        selected.fir_number or f"FIR {selected.id}",
        "FIR",
        {
            "fir_id": selected.id,
            "selected": True,
            "title": selected.title,
        },
    )

    # Selected FIR's own entities are always visible.
    add_fir_entities(selected)

    # -----------------------------------------------------
    # STEP 2: FETCH ONLY VERIFIED DIRECT FIR CONNECTIONS
    # -----------------------------------------------------

    all_links = (
        db.query(InvestigationChainLink)
        .filter(
            InvestigationChainLink.fir_id == selected.id,
            InvestigationChainLink.source_type == "FIR",
            InvestigationChainLink.source_id == selected.id,
            InvestigationChainLink.target_type == "FIR",
        )
        .all()
    )

    # IMPORTANT:
    # PENDING and REJECTED links are NEVER added to graph.
    verified_links = [
        link
        for link in all_links
        if normalise_status(link.review_status) == "VERIFIED"
    ]

    # -----------------------------------------------------
    # STEP 3: LOAD ONLY VERIFIED TARGET FIRs
    # -----------------------------------------------------

    candidate_ids = set()

    for link in verified_links:
        try:
            candidate_ids.add(int(link.target_id))
        except (ValueError, TypeError):
            continue

    candidate_map = {}

    if candidate_ids:
        accessible_candidates = (
            visible_firs(db, current_user)
            .filter(FIR.id.in_(candidate_ids))
            .all()
        )

        candidate_map = {
            fir.id: fir
            for fir in accessible_candidates
        }

    # -----------------------------------------------------
    # STEP 4: ADD VERIFIED FIR NODES AND THEIR ENTITIES
    # -----------------------------------------------------

    for link in verified_links:
        try:
            candidate_id = int(link.target_id)
        except (ValueError, TypeError):
            continue

        candidate = candidate_map.get(candidate_id)

        if not candidate:
            continue

        candidate_node = f"fir-{candidate.id}"

        add_node(
            candidate_node,
            candidate.fir_number or f"FIR {candidate.id}",
            "FIR",
            {
                "fir_id": candidate.id,
                "title": candidate.title,
                "station_id": candidate.station_id,
                "selected": False,
            },
        )

        description = parse_description(link.description)

        edges.append({
            "data": {
                "id": f"link-{link.id}",
                "source": selected_node,
                "target": candidate_node,
                "label": (
                    f"{description.get('score', 0)}% match"
                ),
                "link_id": link.id,
                "review_status": "VERIFIED",
                "relation_type": link.relation_type,
                "score": description.get("score", 0),
                "reasons": description.get("reasons", []),
            }
        })

        # Only verified FIR's entities are added.
        add_fir_entities(candidate)

    # -----------------------------------------------------
    # STEP 5: FINAL GRAPH SAFETY CHECK
    # -----------------------------------------------------

    node_ids = set(nodes.keys())

    edges = [
        edge
        for edge in edges
        if (
            edge["data"]["source"] in node_ids
            and edge["data"]["target"] in node_ids
        )
    ]

    return {
        "selected_fir_id": selected.id,
        "nodes": list(nodes.values()),
        "edges": edges,
        "total_nodes": len(nodes),
        "total_edges": len(edges),
        "verified_connections": len([
            link
            for link in verified_links
            if str(link.target_id).isdigit()
            and int(link.target_id) in candidate_map
        ]),
        "pending_connections_hidden": True,
        "rejected_connections_hidden": True,
    }

# =========================================================
# REVIEW AUTOMATIC LINK
# =========================================================

@router.patch("/chain/{link_id}/review")
def review_chain_link(
    link_id: int,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    link = (
        db.query(InvestigationChainLink)
        .filter(
            InvestigationChainLink.id == link_id
        )
        .first()
    )

    if not link:
        raise HTTPException(
            status_code=404,
            detail="Chain link not found.",
        )

    # User must have access to both FIRs.
    get_visible_fir(
        db,
        current_user,
        link.fir_id,
    )

    if (
        link.target_type == "FIR"
        and link.target_id is not None
    ):
        try:
            target_id = int(link.target_id)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Invalid target FIR reference.",
            )

        get_visible_fir(
            db,
            current_user,
            target_id,
        )

    status_value = str(
        payload.get("review_status", "")
    ).upper().strip()

    remarks = str(
        payload.get("review_remarks") or ""
    ).strip()

    if status_value not in {
        "VERIFIED",
        "REJECTED",
    }:
        raise HTTPException(
            status_code=422,
            detail=(
                "review_status must be VERIFIED or REJECTED."
            ),
        )

    if normalise_status(link.review_status) != "PENDING":
        raise HTTPException(
            status_code=409,
            detail="This suggestion has already been reviewed.",
        )

    if status_value == "REJECTED" and not remarks:
        raise HTTPException(
            status_code=422,
            detail="Remarks are required when rejecting a link.",
        )

    link.review_status = status_value
    link.reviewed_by = current_user.id
    link.reviewed_at = datetime.utcnow()
    link.review_remarks = remarks or None

    try:
        db.commit()
        db.refresh(link)

    except Exception:
        db.rollback()
        raise

    return {
        "message": (
            f"Link {status_value.lower()} successfully."
        ),
        "id": link.id,
        "review_status": normalise_status(
            link.review_status
        ),
    }


# =========================================================
# TIMELINE HELPER
# =========================================================

def add_timeline_item(
    items,
    event_type,
    title,
    description,
    event_date,
    source,
    source_id,
):
    if not event_date:
        return

    items.append({
        "event_type": event_type,
        "title": title,
        "description": description,
        "event_date": as_iso(event_date),
        "source": source,
        "source_id": source_id,
    })


# =========================================================
# INVESTIGATION TIMELINE
# =========================================================

@router.get("/timeline/{fir_id}")
def get_investigation_timeline(
    fir_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fir = get_visible_fir(
        db,
        current_user,
        fir_id,
    )

    items = []

    # FIR registration
    add_timeline_item(
        items,
        "FIR",
        "FIR Registered",
        fir.title,
        fir.created_at,
        "FIR",
        fir.id,
    )

    # Investigator assignment
    if getattr(fir, "assigned_at", None):
        add_timeline_item(
            items,
            "OFFICER",
            "Investigator Assigned",
            "Investigation assignment recorded.",
            fir.assigned_at,
            "FIR",
            fir.id,
        )

    # Evidence
    evidence_records = (
        db.query(Evidence)
        .filter(Evidence.fir_id == fir_id)
        .all()
    )

    for evidence in evidence_records:
        add_timeline_item(
            items,
            "EVIDENCE",
            evidence.evidence_title,
            evidence.description,
            evidence.uploaded_at,
            "EVIDENCE",
            evidence.id,
        )

    # Tasks
    tasks = (
        db.query(Task)
        .filter(Task.related_fir_id == fir_id)
        .all()
    )

    for task in tasks:
        add_timeline_item(
            items,
            "TASK",
            task.task_title,
            task.task_description,
            task.created_at,
            "TASK",
            task.id,
        )

        if getattr(task, "completed_at", None):
            add_timeline_item(
                items,
                "TASK",
                f"Completed: {task.task_title}",
                getattr(
                    task,
                    "completion_remarks",
                    None,
                ),
                task.completed_at,
                "TASK",
                task.id,
            )

    # Investigation chain links
    links = (
        db.query(InvestigationChainLink)
        .filter(
            InvestigationChainLink.fir_id == fir_id
        )
        .all()
    )

    for link in links:
        # Safe access: model may not define created_at.
        created_at = getattr(
            link,
            "created_at",
            None,
        )

        add_timeline_item(
            items,
            "INVESTIGATION_CHAIN",
            "Related FIR suggestion created",
            link.description,
            created_at,
            "CHAIN",
            link.id,
        )

        if getattr(link, "reviewed_at", None):
            add_timeline_item(
                items,
                "INVESTIGATION_CHAIN",
                (
                    "Suggestion "
                    f"{normalise_status(link.review_status)}"
                ),
                getattr(
                    link,
                    "review_remarks",
                    None,
                ),
                link.reviewed_at,
                "CHAIN",
                link.id,
            )

    # Custom events
    custom_events = (
        db.query(InvestigationEvent)
        .filter(
            InvestigationEvent.fir_id == fir_id
        )
        .all()
    )

    for event in custom_events:
        add_timeline_item(
            items,
            "CUSTOM",
            event.title,
            event.description,
            event.event_date,
            "CUSTOM",
            event.id,
        )

    items.sort(
        key=lambda item: item["event_date"] or "",
        reverse=True,
    )

    return {
        "fir": fir_payload(fir),
        "total": len(items),
        "items": items,
    }


# =========================================================
# CREATE CUSTOM TIMELINE EVENT
# =========================================================

@router.post("/timeline")
def create_timeline_event(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fir_id = payload.get("fir_id")

    title = str(
        payload.get("title") or ""
    ).strip()

    description = str(
        payload.get("description") or ""
    ).strip()

    event_type = str(
        payload.get("event_type") or "CUSTOM"
    ).upper().strip()

    if not fir_id:
        raise HTTPException(
            status_code=422,
            detail="fir_id is required.",
        )

    if not title:
        raise HTTPException(
            status_code=422,
            detail="Event title is required.",
        )

    try:
        fir_id = int(fir_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=422,
            detail="Invalid fir_id.",
        )

    fir = get_visible_fir(
        db,
        current_user,
        fir_id,
    )

    raw_date = payload.get("event_date")

    try:
        event_date = datetime.fromisoformat(
            str(raw_date).replace("Z", "+00:00")
        )
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=422,
            detail="event_date must be a valid ISO datetime.",
        )

    # Remove timezone information for compatibility with
    # databases using timezone-naive DateTime columns.
    if event_date.tzinfo is not None:
        event_date = event_date.replace(tzinfo=None)

    event = InvestigationEvent(
        fir_id=fir.id,
        event_type=event_type,
        title=title,
        description=description or None,
        event_date=event_date,
        created_by=current_user.id,
    )

    try:
        db.add(event)
        db.commit()
        db.refresh(event)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Timeline event created successfully.",
        "id": event.id,
    }


# =========================================================
# DELETE CUSTOM TIMELINE EVENT
# =========================================================

@router.delete("/timeline/events/{event_id}")
def delete_timeline_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event = (
        db.query(InvestigationEvent)
        .filter(
            InvestigationEvent.id == event_id
        )
        .first()
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="Timeline event not found.",
        )

    get_visible_fir(
        db,
        current_user,
        event.fir_id,
    )

    if (
        event.created_by != current_user.id
        and get_role(current_user) != "ADMIN"
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "You can delete only your own custom events."
            ),
        )

    try:
        db.delete(event)
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Timeline event deleted successfully."
    }
