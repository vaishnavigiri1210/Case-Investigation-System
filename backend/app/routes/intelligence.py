

import csv
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import text, bindparam

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user

from backend.app.models.user import User
from backend.app.models.fir import FIR
from backend.app.models.case_link import CaseLink
from backend.app.models.task import Task
from backend.app.services.graph_service import get_graph_analysis

from backend.app.routes.crime_patterns import (
    build_temporal_analysis,
    build_location_analysis,
    build_station_comparison,
)


router = APIRouter(
    prefix="/api/intelligence",
    tags=["Advanced Intelligence Dashboard"],
)

# Project root: .../police-case-system
PROJECT_ROOT = Path(__file__).resolve().parents[3]

MODEL_METADATA_PATH = (
    PROJECT_ROOT
    / "ai_ml"
    / "models"
    / "saved_models"
    / "case_pair_model_metadata.json"
)
GROUND_TRUTH_PATH = PROJECT_ROOT / "ai_ml" / "dataset" / "ground_truth_pairs.csv"


# =========================================================
# ROLE AND ACCESS HELPERS
# =========================================================

def role_name(user: User) -> str:
    """Safely read a role stored as a string or Enum."""
    value = getattr(user, "role", "")
    return str(getattr(value, "value", value)).strip().upper()


def get_visible_fir_query(db: Session, user: User):
    """
    Confirmed project FIR permissions:

    ADMIN:
        All FIRs.

    CHIEF_OFFICER / STATION_OFFICER:
        FIRs belonging to their own station.

    INVESTIGATOR:
        FIRs assigned to that investigator.
    """
    role = role_name(user)
    query = db.query(FIR)

    if role == "ADMIN":
        return query

    if role in {"CHIEF_OFFICER", "STATION_OFFICER"}:
        if user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not assigned to a police station.",
            )

        return query.filter(FIR.station_id == user.station_id)

    if role == "INVESTIGATOR":
        return query.filter(FIR.assigned_to == user.id)

    raise HTTPException(
        status_code=403,
        detail="Your role is not permitted to access intelligence analytics.",
    )


def get_visible_links_query(db: Session, user: User):
    """
    A case link is visible when at least one endpoint FIR is visible
    to the current user.

    This allows authorized Chief Officers and Investigators to see
    cross-station candidate links involving their visible FIRs.
    """
    visible_fir_ids = (
        get_visible_fir_query(db, user)
        .with_entities(FIR.id)
        .subquery()
    )

    return db.query(CaseLink).filter(
        (CaseLink.fir_id_1.in_(visible_fir_ids))
        | (CaseLink.fir_id_2.in_(visible_fir_ids))
    )


def get_visible_fir_ids(db: Session, user: User) -> set[int]:
    """Return the authenticated user's FIR IDs for safe serialization."""
    rows = (
        get_visible_fir_query(db, user)
        .with_entities(FIR.id)
        .all()
    )
    return {int(row[0]) for row in rows}


def get_period_firs(
    db: Session,
    user: User,
    days: int,
) -> list[FIR]:
    if days < 1 or days > 3650:
        raise HTTPException(
            status_code=422,
            detail="days must be between 1 and 3650.",
        )

    cutoff = datetime.utcnow() - timedelta(days=days)

    return (
        get_visible_fir_query(db, user)
        .options(
            joinedload(FIR.station),
            joinedload(FIR.registered_user),
        )
        .filter(FIR.incident_date >= cutoff)
        .order_by(FIR.incident_date.desc(), FIR.id.desc())
        .all()
    )


# =========================================================
# MODEL METADATA
# =========================================================

def load_model_metadata() -> dict[str, Any]:
    """Load saved model evaluation metadata without failing the API."""
    if not MODEL_METADATA_PATH.exists():
        return {
            "available": False,
            "message": "Model metadata file was not found.",
        }

    try:
        with MODEL_METADATA_PATH.open("r", encoding="utf-8") as file:
            metadata = json.load(file)

        if not isinstance(metadata, dict):
            raise ValueError("Model metadata must contain a JSON object.")

        return {
            "available": True,
            "model_name": metadata.get("model_name"),
            "model_version": metadata.get("model_version"),
            "trained_at": metadata.get("trained_at_utc"),
            "dataset_size": metadata.get("dataset_size"),
            "train_records": metadata.get("train_records"),
            "test_records": metadata.get("test_records"),
            "class_distribution": metadata.get("class_distribution"),
            "selected_metrics": metadata.get(
                "selected_model_metrics", {}
            ),
            "model_comparison": metadata.get(
                "model_comparison", {}
            ),
            "limitations": metadata.get("limitations", []),
            "evaluation_source": (
                "Saved test-set metadata from the model training dataset."
            ),
        }

    except (OSError, json.JSONDecodeError, TypeError, ValueError) as error:
        return {
            "available": False,
            "message": f"Model metadata could not be read: {str(error)}",
        }


# =========================================================
# DATABASE-BACKED SYNTHETIC PAIR METRICS
# =========================================================

def _safe_probability(value: Any) -> float | None:
    try:
        if value is None:
            return None
        number = float(value)
        return max(0.0, min(1.0, number))
    except (TypeError, ValueError):
        return None


def _binary_metrics_from_database(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate binary link-vs-non-link metrics from DB-stored predictions."""
    tp = fp = tn = fn = 0
    scored: list[tuple[float, int]] = []
    for row in rows:
        truth = 1 if row["ground_truth_label"] in {"STRONG", "PARTIAL"} else 0
        prediction = 1 if row["predicted_label"] in {"STRONG", "PARTIAL"} else 0
        score = _safe_probability(row.get("ml_score"))
        if truth == 1 and prediction == 1:
            tp += 1
        elif truth == 0 and prediction == 1:
            fp += 1
        elif truth == 0 and prediction == 0:
            tn += 1
        else:
            fn += 1
        if score is not None:
            scored.append((score, truth))

    total = tp + fp + tn + fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    accuracy = (tp + tn) / total if total else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0

    # Rank-based ROC-AUC with tie handling; no extra ML dependency in the API route.
    positives = [score for score, label in scored if label == 1]
    negatives = [score for score, label in scored if label == 0]
    auc = None
    if positives and negatives:
        wins = 0.0
        for positive in positives:
            for negative in negatives:
                if positive > negative:
                    wins += 1.0
                elif positive == negative:
                    wins += 0.5
        auc = wins / (len(positives) * len(negatives))

    return {
        "accuracy": round(accuracy, 6),
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1_score": round(f1, 6),
        "roc_auc": round(auc, 6) if auc is not None else None,
        "false_positive_rate": round(fpr, 6),
        "confusion_matrix": {
            "true_negative": tn,
            "false_positive": fp,
            "false_negative": fn,
            "true_positive": tp,
        },
    }


def build_database_model_performance(db: Session, user: User) -> dict[str, Any]:
    """Join the private ground-truth manifest to case_links and score DB predictions.

    Ground-truth labels are never written to case_links. Metrics use held-out TEST
    scenario groups only. The response contains aggregate model metrics, never FIR details.
    """
    metadata = load_model_metadata()
    if not GROUND_TRUTH_PATH.exists():
        metadata.update({
            "available": False,
            "message": "Ground-truth pair manifest was not found. Generate and train the synthetic dataset first.",
            "pair_label_distribution": {"strong": 0, "partial": 0, "non_match": 0, "total": 0},
        })
        return metadata

    try:
        with GROUND_TRUTH_PATH.open("r", newline="", encoding="utf-8-sig") as file:
            manifest = list(csv.DictReader(file))
    except (OSError, csv.Error) as error:
        metadata.update({"available": False, "message": f"Ground-truth manifest could not be read: {error}"})
        return metadata

    # Model-quality figures are dataset-level aggregates, not FIR details.
    # The manifest contains only this synthetic dataset's pair IDs, so unrelated
    # live/project case links are ignored even though the query is global.
    all_links = db.query(CaseLink).all()
    link_map: dict[tuple[int, int], CaseLink] = {}
    for link in all_links:
        pair = tuple(sorted((int(link.fir_id_1), int(link.fir_id_2))))
        link_map[pair] = link

    label_counts = Counter()
    matched_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    for item in manifest:
        try:
            pair = tuple(sorted((int(item["fir_id_1"]), int(item["fir_id_2"]))))
        except (KeyError, TypeError, ValueError):
            continue
        link = link_map.get(pair)
        if link is None:
            continue
        label = str(item.get("ground_truth_label", "")).upper()
        if label not in {"STRONG", "PARTIAL", "NON_MATCH"}:
            continue
        label_counts[label] += 1
        explanation = parse_link_explanation(link)
        predicted = str(explanation.get("ml_prediction", "")).upper()
        if predicted not in {"STRONG", "PARTIAL", "NON_MATCH"}:
            # If the model prediction is missing, do not invent one from review_status.
            continue
        row = {
            "ground_truth_label": label,
            "predicted_label": predicted,
            "ml_score": safe_float(link.ml_score),
            "split": str(item.get("split", "UNASSIGNED")).upper(),
        }
        matched_rows.append(row)
        if row["split"] == "TEST":
            test_rows.append(row)

    distribution = {
        "strong": label_counts.get("STRONG", 0),
        "partial": label_counts.get("PARTIAL", 0),
        "non_match": label_counts.get("NON_MATCH", 0),
        "total": sum(label_counts.values()),
    }
    if not test_rows:
        metadata.update({
            "available": False,
            "message": "No held-out pair predictions were found in the database for the current user's visible FIRs.",
            "pair_label_distribution": distribution,
            "evaluation_source": "Database case_links joined to ground_truth_pairs.csv",
        })
        return metadata

    database_metrics = _binary_metrics_from_database(test_rows)
    selected_model_name = metadata.get("model_name") or "Selected Model"
    metadata.update({
        "available": True,
        "selected_metrics": database_metrics,
        "model_comparison": {selected_model_name: database_metrics},
        "evaluated_database_pairs": len(matched_rows),
        "evaluated_test_pairs": len(test_rows),
        "pair_label_distribution": distribution,
        "evaluation_source": "Recomputed from database case_links predictions joined to held-out labels in ai_ml/dataset/ground_truth_pairs.csv.",
        "evaluation_notice": "Synthetic academic evaluation only; not real-world police performance.",
    })
    return metadata


# =========================================================
# CASE-LINK SERIALIZATION
# =========================================================

def parse_link_explanation(link: CaseLink) -> dict[str, Any]:
    raw = link.explanation

    if not raw:
        return {}

    if isinstance(raw, dict):
        return raw

    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except (ValueError, TypeError):
        return {"text": str(raw)}


def safe_float(value):
    if value is None:
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fir_summary(fir: FIR | None) -> dict[str, Any] | None:
    if fir is None:
        return None

    station = getattr(fir, "station", None)

    return {
        "id": fir.id,
        "fir_number": getattr(fir, "fir_number", None),
        "title": getattr(fir, "title", None),
        "incident_type": getattr(fir, "incident_type", None),
        "crime_category": getattr(fir, "crime_category", None),
        "status": str(
            getattr(
                getattr(fir, "status", None),
                "value",
                getattr(fir, "status", ""),
            )
        ),
        "station_id": getattr(fir, "station_id", None),
        "station_name": (
            station.station_name if station else "Unknown Station"
        ),
    }


def link_to_dict(
    link: CaseLink,
    visible_fir_ids: set[int] | None = None,
) -> dict[str, Any]:
    """
    Serialize a case-link without exposing an FIR outside the user's scope.

    If only one endpoint FIR is visible, the other is represented as a
    restricted external FIR and attribute-level details are withheld.
    """
    explanation = parse_link_explanation(link)

    first_visible = (
        visible_fir_ids is None
        or int(link.fir_id_1) in visible_fir_ids
    )
    second_visible = (
        visible_fir_ids is None
        or int(link.fir_id_2) in visible_fir_ids
    )
    both_firs_visible = first_visible and second_visible

    matched = link.matched_attributes or {}
    different = link.different_attributes or {}
    missing = link.missing_attributes or []

    if isinstance(matched, str):
        try:
            matched = json.loads(matched)
        except (ValueError, TypeError):
            matched = {"text": matched}

    if isinstance(different, str):
        try:
            different = json.loads(different)
        except (ValueError, TypeError):
            different = {"text": different}

    if isinstance(missing, str):
        try:
            missing = json.loads(missing)
        except (ValueError, TypeError):
            missing = [missing]

    restricted_fir = {
        "id": None,
        "fir_number": "Restricted external FIR",
        "title": None,
        "incident_type": None,
        "crime_category": None,
        "status": "RESTRICTED",
        "station_id": None,
        "station_name": "Restricted",
    }

    return {
        "id": link.id,
        "fir_1": fir_summary(link.fir_1) if first_visible else restricted_fir.copy(),
        "fir_2": fir_summary(link.fir_2) if second_visible else restricted_fir.copy(),
        "both_firs_visible": both_firs_visible,
        "math_score": safe_float(link.math_score),
        "ml_score": safe_float(link.ml_score),
        "final_review_score": safe_float(link.final_review_score),
        "matched_attributes": matched if both_firs_visible else {},
        "different_attributes": different if both_firs_visible else {},
        "missing_attributes": missing if both_firs_visible else [],
        "mathematical_explanation": explanation if both_firs_visible else {},
        "ml_prediction": explanation.get("ml_prediction") if both_firs_visible else None,
        "ml_model_version": link.ml_model_version,
        "review_status": str(
            getattr(link.review_status, "value", link.review_status)
        ),
        "review_remarks": link.review_remarks if both_firs_visible else None,
        "created_at": link.created_at.isoformat() if link.created_at else None,
        "human_review_required": True,
    }


def case_link_options():
    """Eager-load FIR and station data for safe response serialization."""
    return (
        joinedload(CaseLink.fir_1).joinedload(FIR.station),
        joinedload(CaseLink.fir_2).joinedload(FIR.station),
    )


# =========================================================
# INTELLIGENCE OVERVIEW
# =========================================================

@router.get("/overview")
def intelligence_overview(
    days: int = Query(default=365, ge=1, le=3650),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cutoff = datetime.utcnow() - timedelta(days=days)

    firs = get_period_firs(db, current_user, days)
    visible_fir_ids = get_visible_fir_ids(db, current_user)

    # The period selector applies to case links by their creation date.
    links_query = (
        get_visible_links_query(db, current_user)
        .filter(CaseLink.created_at >= cutoff)
    )

    total_links = links_query.count()
    pending = links_query.filter(CaseLink.review_status == "PENDING").count()
    accepted = links_query.filter(CaseLink.review_status == "ACCEPTED").count()
    rejected = links_query.filter(CaseLink.review_status == "REJECTED").count()
    needs_information = links_query.filter(
        CaseLink.review_status == "NEEDS_MORE_INFORMATION"
    ).count()

    recent_links = (
        links_query
        .options(*case_link_options())
        .order_by(CaseLink.created_at.desc(), CaseLink.id.desc())
        .limit(20)
        .all()
    )

    math_scores = [
        float(link.math_score)
        for link in recent_links
        if link.math_score is not None
    ]
    ml_scores = [
        float(link.ml_score)
        for link in recent_links
        if link.ml_score is not None
    ]

    average_math = (
        round(sum(math_scores) / len(math_scores), 4)
        if math_scores else None
    )
    average_ml = (
        round(sum(ml_scores) / len(ml_scores), 4)
        if ml_scores else None
    )

    incident_types = Counter(
        (fir.incident_type or "Not specified").strip()
        for fir in firs
    )
    crime_categories = Counter(
        (getattr(fir, "crime_category", None) or "Not specified").strip()
        for fir in firs
    )

    model_performance = build_database_model_performance(db, current_user)

    return {
        "period_days": days,
        "overview": {
            "total_firs": len(firs),
            "total_case_links": total_links,
            "pending_reviews": pending,
            "accepted_links": accepted,
            "rejected_links": rejected,
            "needs_more_information": needs_information,
            "average_math_score_recent_links": average_math,
            "average_ml_score_recent_links": average_ml,
        },
        "case_link_reviews": {
            "pending": pending,
            "accepted": accepted,
            "rejected": rejected,
            "needs_more_information": needs_information,
        },
        "incident_type_distribution": [
            {"type": name, "count": count}
            for name, count in incident_types.most_common(15)
        ],
        "crime_category_distribution": [
            {"category": name, "count": count}
            for name, count in crime_categories.most_common(15)
        ],
        "temporal_analysis": build_temporal_analysis(firs),
        "spatial_analysis": build_location_analysis(firs),
        "station_comparison": build_station_comparison(firs),
        "recent_case_links": [
            link_to_dict(link, visible_fir_ids)
            for link in recent_links
        ],
        "pair_label_distribution": model_performance.get(
            "pair_label_distribution", {"strong": 0, "partial": 0, "non_match": 0, "total": 0}
        ),
        "model_performance": model_performance,
        "notice": (
            "Mathematical and ML outputs are investigative leads only. "
            "They do not establish guilt, intent, or a confirmed relationship. "
            "Authorized officer review is required."
        ),
    }


# =========================================================
# CASE LINKS
# =========================================================

@router.get("/case-links")
def intelligence_case_links(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    links = (
        get_visible_links_query(db, current_user)
        .options(*case_link_options())
        .order_by(CaseLink.created_at.desc(), CaseLink.id.desc())
        .limit(limit)
        .all()
    )

    visible_fir_ids = get_visible_fir_ids(db, current_user)

    return {
        "total": len(links),
        "items": [
            link_to_dict(link, visible_fir_ids)
            for link in links
        ],
    }


# =========================================================
# SINGLE CASE-LINK DETAIL
# =========================================================

@router.get("/case-links/{link_id}")
def intelligence_case_link_detail(
    link_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    link = (
        get_visible_links_query(db, current_user)
        .options(*case_link_options())
        .filter(CaseLink.id == link_id)
        .first()
    )

    if link is None:
        raise HTTPException(
            status_code=404,
            detail="Case link was not found or you do not have permission to view it.",
        )

    return link_to_dict(link, get_visible_fir_ids(db, current_user))


# =========================================================
# AUTHORIZED INVESTIGATION NETWORK
# =========================================================

@router.get("/network")
def intelligence_network(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return the existing graph-service output for the dashboard.

    The graph service enforces the same FIR visibility rules as the
    Graph Analysis module. Pending, rejected and needs-information
    case links are excluded; only ACCEPTED case links are represented.
    """
    role = role_name(current_user)
    station_id = (
        current_user.station_id
        if role in {"CHIEF_OFFICER", "STATION_OFFICER"}
        else None
    )

    result = get_graph_analysis(
        db=db,
        station_id=station_id,
        include_pending=False,
        user_id=current_user.id,
        role=role,
    )

    accepted_links = (
        get_visible_links_query(db, current_user)
        .filter(CaseLink.review_status == "ACCEPTED")
        .all()
    )
    link_ids_by_pair = {
        tuple(sorted((int(link.fir_id_1), int(link.fir_id_2)))): int(link.id)
        for link in accepted_links
    }

    def fir_id_from_node(node_id: str) -> int | None:
        if not isinstance(node_id, str) or ":" not in node_id:
            return None
        prefix, value = node_id.split(":", 1)
        if prefix not in {"FIR", "FIR_EXTERNAL"}:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    for edge in result.get("edges", []):
        edge_data = edge.get("data", {})
        if edge_data.get("type") != "CASE_LINK":
            continue

        first_id = fir_id_from_node(edge_data.get("source"))
        second_id = fir_id_from_node(edge_data.get("target"))
        if first_id is None or second_id is None:
            continue

        link_id = link_ids_by_pair.get(tuple(sorted((first_id, second_id))))
        if link_id is not None:
            edge_data["link_id"] = link_id

    return {
        "node_count": result.get("node_count", 0),
        "edge_count": result.get("edge_count", 0),
        "component_count": result.get("component_count", 0),
        "accepted_links": result.get("accepted_case_links", 0),
        "nodes": result.get("nodes", []),
        "edges": result.get("edges", []),
        "notice": (
            "The network contains authorized FIR records and accepted "
            "case links only. External FIR details remain restricted."
        ),
    }


# =========================================================
# MODEL PERFORMANCE
# =========================================================

@router.get("/model-performance")
def intelligence_model_performance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return build_database_model_performance(db, current_user)



# =========================================================
# FIR-BASED INTELLIGENCE EXPLORER
# =========================================================

@router.get("/fir-search")
def intelligence_fir_search(
    q: str = Query(..., min_length=2, max_length=50),
    limit: int = Query(default=10, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Search only FIRs visible to the authenticated user.
    Search by FIR number.
    """
    search_value = q.strip()

    if not search_value:
        raise HTTPException(
            status_code=422,
            detail="Enter an FIR number.",
        )

    query = (
        get_visible_fir_query(db, current_user)
        .options(joinedload(FIR.station))
        .filter(FIR.fir_number.ilike(f"%{search_value}%"))
        .order_by(FIR.incident_date.desc(), FIR.id.desc())
        .limit(limit)
    )

    rows = query.all()

    return {
        "total": len(rows),
        "items": [
            {
                "id": fir.id,
                "fir_number": fir.fir_number,
                "title": fir.title,
                "incident_type": fir.incident_type,
                "incident_date": (
                    fir.incident_date.isoformat()
                    if fir.incident_date else None
                ),
                "status": str(
                    getattr(fir.status, "value", fir.status)
                ),
                "station_name": (
                    fir.station.station_name
                    if fir.station else "Unknown Station"
                ),
            }
            for fir in rows
        ],
    }


@router.get("/fir-profile/{fir_id}")
def intelligence_fir_profile(
    fir_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return one FIR profile and its candidate relationships.
    Other FIR information is restricted using existing visibility rules.
    """
    fir = (
        get_visible_fir_query(db, current_user)
        .options(
            joinedload(FIR.station),
            joinedload(FIR.registered_user),
        )
        .filter(FIR.id == fir_id)
        .first()
    )

    if fir is None:
        raise HTTPException(
            status_code=404,
            detail="FIR not found or access denied.",
        )

    visible_fir_ids = get_visible_fir_ids(db, current_user)

    links = (
        get_visible_links_query(db, current_user)
        .options(*case_link_options())
        .filter(
            (CaseLink.fir_id_1 == fir_id)
            | (CaseLink.fir_id_2 == fir_id)
        )
        .order_by(CaseLink.created_at.desc(), CaseLink.id.desc())
        .limit(limit)
        .all()
    )

    return {
        "fir": {
            "id": fir.id,
            "fir_number": fir.fir_number,
            "title": fir.title,
            "description": fir.description,
            "incident_type": fir.incident_type,
            "crime_category": fir.crime_category,
            "incident_date": (
                fir.incident_date.isoformat()
                if fir.incident_date else None
            ),
            "incident_time": (
                fir.incident_time.isoformat()
                if fir.incident_time else None
            ),
            "incident_location": fir.incident_location,
            "city": fir.city,
            "district": fir.district,
            "state": fir.state,
            "latitude": (
                float(fir.latitude)
                if fir.latitude is not None else None
            ),
            "longitude": (
                float(fir.longitude)
                if fir.longitude is not None else None
            ),
            "modus_operandi": fir.modus_operandi,
            "status": str(
                getattr(fir.status, "value", fir.status)
            ),
            "priority": str(
                getattr(fir.priority, "value", fir.priority)
            ),
            "station_id": fir.station_id,
            "station_name": (
                fir.station.station_name
                if fir.station else "Unknown Station"
            ),
        },
        "total_candidate_links": len(links),
        "candidate_links": [
            link_to_dict(link, visible_fir_ids)
            for link in links
        ],
        "notice": (
            "Mathematical similarity and ML outputs are investigative "
            "leads only. They do not establish guilt or prove a relationship. "
            "Officer review remains mandatory."
        ),
    }


@router.get("/fir-network/{fir_id}")
def intelligence_fir_network(
    fir_id: int,
    limit: int = Query(default=30, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Build a small on-demand network around one authorized FIR.
    Only ACCEPTED links are displayed.
    External FIR identities remain hidden.
    """
    selected_fir = (
        get_visible_fir_query(db, current_user)
        .options(joinedload(FIR.station))
        .filter(FIR.id == fir_id)
        .first()
    )

    if selected_fir is None:
        raise HTTPException(
            status_code=404,
            detail="FIR not found or access denied.",
        )

    visible_fir_ids = get_visible_fir_ids(db, current_user)

    links = (
        get_visible_links_query(db, current_user)
        .options(*case_link_options())
        .filter(
            CaseLink.review_status == "ACCEPTED"
        )
        .filter(
            (CaseLink.fir_id_1 == fir_id)
            | (CaseLink.fir_id_2 == fir_id)
        )
        .order_by(CaseLink.created_at.desc(), CaseLink.id.desc())
        .limit(limit)
        .all()
    )

    selected_node_id = f"FIR:{selected_fir.id}"

    nodes = {
        selected_node_id: {
            "data": {
                "id": selected_node_id,
                "fir_id": selected_fir.id,
                "label": selected_fir.fir_number,
                "type": "FIR",
                "selected": True,
            }
        }
    }

    edges = []

    for link in links:
        first_is_visible = int(link.fir_id_1) in visible_fir_ids
        second_is_visible = int(link.fir_id_2) in visible_fir_ids

        if int(link.fir_id_1) == fir_id:
            other_fir = link.fir_2
            other_is_visible = second_is_visible
        else:
            other_fir = link.fir_1
            other_is_visible = first_is_visible

        if other_is_visible and other_fir is not None:
            other_node_id = f"FIR:{other_fir.id}"

            nodes[other_node_id] = {
                "data": {
                    "id": other_node_id,
                    "fir_id": other_fir.id,
                    "label": other_fir.fir_number,
                    "type": "FIR",
                    "selected": False,
                }
            }
        else:
            other_node_id = f"EXTERNAL:{link.id}"

            nodes[other_node_id] = {
                "data": {
                    "id": other_node_id,
                    "label": "Restricted FIR",
                    "type": "EXTERNAL_FIR",
                    "selected": False,
                }
            }

        edges.append({
            "data": {
                "id": f"LINK:{link.id}",
                "source": selected_node_id,
                "target": other_node_id,
                "link_id": link.id,
                "status": "ACCEPTED",
                "math_score": (
                    float(link.math_score)
                    if link.math_score is not None else None
                ),
                "ml_score": (
                    float(link.ml_score)
                    if link.ml_score is not None else None
                ),
            }
        })

    return {
        "selected_fir_id": fir_id,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "accepted_links": len(edges),
        "nodes": list(nodes.values()),
        "edges": edges,
        "notice": (
            "This graph shows only the selected FIR and its direct "
            "officer-accepted relationships. External FIR details are restricted."
        ),
    }

# =========================================================
# INTELLIGENCE DASHBOARD ENHANCEMENT DATA
# Uses actual MySQL tables and authenticated FIR visibility.
# =========================================================

@router.get("/enhancement-data")
def intelligence_enhancement_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    visible_ids = sorted(get_visible_fir_ids(db, current_user))
    role = role_name(current_user)

    empty_result = {
        "data_quality": {},
        "recurring_persons": [],
        "recurring_vehicles": [],
        "recurring_evidence": [],
        "monthly_activity": [],
        "task_workload": [],
        "review_age": {},
    }

    if not visible_ids:
        return empty_result

    def run_query(sql: str, params: dict | None = None):
        statement = text(sql).bindparams(
            bindparam("fir_ids", expanding=True)
        )
        return db.execute(
            statement,
            {"fir_ids": visible_ids, **(params or {})}
        ).mappings().all()

    # -----------------------------------------------------
    # 1. FIR DATA QUALITY
    # -----------------------------------------------------

    quality_rows = run_query("""
        SELECT
            COUNT(*) AS total_firs,

            SUM(
                CASE WHEN incident_location IS NULL
                OR TRIM(incident_location) = ''
                THEN 1 ELSE 0 END
            ) AS missing_location,

            SUM(
                CASE WHEN latitude IS NULL OR longitude IS NULL
                THEN 1 ELSE 0 END
            ) AS missing_coordinates,

            SUM(
                CASE WHEN incident_type IS NULL
                OR TRIM(incident_type) = ''
                THEN 1 ELSE 0 END
            ) AS missing_incident_type,

            SUM(
                CASE WHEN incident_date IS NULL
                THEN 1 ELSE 0 END
            ) AS missing_incident_date,

            SUM(
                CASE WHEN modus_operandi IS NULL
                OR TRIM(modus_operandi) = ''
                THEN 1 ELSE 0 END
            ) AS missing_modus_operandi

        FROM firs
        WHERE id IN :fir_ids
    """)

    quality = dict(quality_rows[0]) if quality_rows else {}

    # -----------------------------------------------------
    # 2. RECURRING PERSONS
    # -----------------------------------------------------

    persons = run_query("""
        SELECT
            p.id,
            p.full_name,
            COUNT(DISTINCT fp.fir_id) AS fir_count,
            GROUP_CONCAT(
                DISTINCT f.fir_number
                ORDER BY f.fir_number
                SEPARATOR ', '
            ) AS fir_numbers

        FROM fir_persons fp
        INNER JOIN persons p ON p.id = fp.person_id
        INNER JOIN firs f ON f.id = fp.fir_id

        WHERE fp.fir_id IN :fir_ids

        GROUP BY p.id, p.full_name
        HAVING COUNT(DISTINCT fp.fir_id) > 1

        ORDER BY fir_count DESC
        LIMIT 10
    """)

    # -----------------------------------------------------
    # 3. RECURRING VEHICLES
    # -----------------------------------------------------

    vehicles = run_query("""
        SELECT
            v.id,
            v.registration_number,
            v.vehicle_type,
            v.brand,
            v.model,
            COUNT(DISTINCT fv.fir_id) AS fir_count

        FROM fir_vehicles fv
        INNER JOIN vehicles v ON v.id = fv.vehicle_id

        WHERE fv.fir_id IN :fir_ids

        GROUP BY
            v.id,
            v.registration_number,
            v.vehicle_type,
            v.brand,
            v.model

        HAVING COUNT(DISTINCT fv.fir_id) > 1

        ORDER BY fir_count DESC
        LIMIT 10
    """)

    # -----------------------------------------------------
    # 4. RECURRING EVIDENCE HASHES
    # -----------------------------------------------------

    evidence = run_query("""
        SELECT
            file_hash,
            COUNT(DISTINCT fir_id) AS fir_count,
            COUNT(*) AS evidence_count

        FROM evidence

        WHERE fir_id IN :fir_ids
          AND file_hash IS NOT NULL
          AND TRIM(file_hash) <> ''

        GROUP BY file_hash
        HAVING COUNT(DISTINCT fir_id) > 1

        ORDER BY fir_count DESC
        LIMIT 10
    """)

    # -----------------------------------------------------
    # 5. MONTHLY FIR ACTIVITY
    # -----------------------------------------------------

    monthly = run_query("""
        SELECT
            DATE_FORMAT(incident_date, '%Y-%m') AS month,
            COUNT(*) AS fir_count

        FROM firs

        WHERE id IN :fir_ids

        GROUP BY DATE_FORMAT(incident_date, '%Y-%m')
        ORDER BY month ASC
    """)

    # -----------------------------------------------------
    # 6. TASK WORKLOAD
    # -----------------------------------------------------

    task_sql = """
        SELECT
            s.id AS station_id,
            s.station_name,
            t.status,
            COUNT(*) AS task_count,
            SUM(
                CASE
                    WHEN t.due_date IS NOT NULL
                     AND t.due_date < UTC_TIMESTAMP()
                     AND t.status NOT IN ('COMPLETED', 'CANCELLED')
                    THEN 1 ELSE 0
                END
            ) AS overdue_count

        FROM tasks t
        INNER JOIN stations s
            ON s.id = t.assigned_station_id

        WHERE (
            t.related_fir_id IN :fir_ids
            OR t.related_fir_id IS NULL
        )
    """

    task_params = {}

    if role == "INVESTIGATOR":
        task_sql += " AND t.assigned_to = :user_id "
        task_params["user_id"] = current_user.id

    elif role in {"CHIEF_OFFICER", "STATION_OFFICER"}:
        task_sql += " AND t.assigned_station_id = :station_id "
        task_params["station_id"] = current_user.station_id

    task_sql += """
        GROUP BY s.id, s.station_name, t.status
        ORDER BY s.station_name, t.status
    """

    task_rows = run_query(task_sql, task_params)

    # -----------------------------------------------------
    # 7. CASE-LINK REVIEW AGE
    # -----------------------------------------------------

    review_rows = run_query("""
        SELECT
            review_status,
            COUNT(*) AS total,
            AVG(
                CASE
                    WHEN review_status = 'PENDING'
                    THEN TIMESTAMPDIFF(
                        HOUR,
                        created_at,
                        UTC_TIMESTAMP()
                    )
                    ELSE NULL
                END
            ) AS average_pending_hours,

            SUM(
                CASE
                    WHEN review_status = 'PENDING'
                     AND created_at < UTC_TIMESTAMP() - INTERVAL 7 DAY
                    THEN 1 ELSE 0
                END
            ) AS pending_over_7_days

        FROM case_links

        WHERE fir_id_1 IN :fir_ids
           OR fir_id_2 IN :fir_ids

        GROUP BY review_status
    """)

    review_age = {
        str(row["review_status"]): {
            "total": int(row["total"] or 0),
            "average_pending_hours": (
                round(float(row["average_pending_hours"]), 1)
                if row["average_pending_hours"] is not None
                else None
            ),
            "pending_over_7_days": int(
                row["pending_over_7_days"] or 0
            ),
        }
        for row in review_rows
    }

    return {
        "data_quality": {
            key: int(value or 0)
            for key, value in quality.items()
        },
        "recurring_persons": [dict(row) for row in persons],
        "recurring_vehicles": [dict(row) for row in vehicles],
        "recurring_evidence": [dict(row) for row in evidence],
        "monthly_activity": [dict(row) for row in monthly],
        "task_workload": [dict(row) for row in task_rows],
        "review_age": review_age,
    }

# =========================================================
# MONTHLY FIR RECORDS
# Returns authorized FIR records for a selected month and year.
# =========================================================

@router.get("/monthly-records")
def intelligence_monthly_fir_records(
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=2000, le=2100),
    limit: int = Query(default=500, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return FIR records for the selected calendar month.

    Access is restricted using the same FIR visibility rules
    as the rest of the Intelligence Dashboard.
    """

    try:
        start_date = datetime(year, month, 1)

        if month == 12:
            end_date = datetime(year + 1, 1, 1)
        else:
            end_date = datetime(year, month + 1, 1)

    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid month or year.",
        )

    base_query = (
        get_visible_fir_query(db, current_user)
        .filter(
            FIR.incident_date >= start_date,
            FIR.incident_date < end_date,
        )
    )

    total = base_query.count()

    records = (
        base_query
        .options(joinedload(FIR.station))
        .order_by(FIR.incident_date.desc(), FIR.id.desc())
        .limit(limit)
        .all()
    )

    items = []

    for fir in records:
        items.append({
            "id": fir.id,
            "fir_number": fir.fir_number,
            "title": fir.title,
            "description": fir.description,
            "incident_type": fir.incident_type,
            "crime_category": fir.crime_category,
            "incident_date": (
                fir.incident_date.isoformat()
                if fir.incident_date else None
            ),
            "incident_time": (
                fir.incident_time.isoformat()
                if fir.incident_time else None
            ),
            "incident_location": fir.incident_location,
            "city": fir.city,
            "district": fir.district,
            "state": fir.state,
            "status": str(
                getattr(fir.status, "value", fir.status)
            ),
            "priority": str(
                getattr(fir.priority, "value", fir.priority)
            ),
            "station_name": (
                fir.station.station_name
                if fir.station else "Unknown Station"
            ),
        })

    return {
        "month": month,
        "year": year,
        "total": total,
        "returned": len(items),
        "limit": limit,
        "items": items,
    }