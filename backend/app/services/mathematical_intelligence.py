
# backend/app/services/mathematical_intelligence.py

from collections import Counter, defaultdict
from datetime import datetime, date
from math import isfinite, log2, hypot
import random
import statistics

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.models.fir import FIR
from backend.app.models.case_link import CaseLink
from backend.app.models.task import Task
from backend.app.models.user import User
from backend.app.models.investigation_intelligence import InvestigationEvent
from backend.app.models.allocation_run import AllocationRun
from backend.app.models.allocation_recommendation import AllocationRecommendation


# ============================================================
# COMMON HELPERS
# ============================================================

def _value(value):
    """Convert SQLAlchemy enum values into comparable strings."""
    if value is None:
        return None

    if hasattr(value, "value"):
        value = value.value

    return str(value).upper().strip()


def _number(value, default=0.0):
    try:
        result = float(value)

        if not isfinite(result):
            return default

        return result

    except (TypeError, ValueError, OverflowError):
        return default


def _safe_datetime(value):
    if isinstance(value, datetime):
        return value

    return None


def _datetime_key(value):
    """Normalize aware and naive datetimes for safe sorting."""
    value = _safe_datetime(value)

    if value is None:
        return datetime.min

    if value.tzinfo is not None:
        return value.replace(tzinfo=None)

    return value


def _is_active_task(task):
    return _value(
        getattr(task, "status", None)
    ) not in {
        "COMPLETED",
        "CANCELLED",
        "CLOSED",
    }


def _is_chief_officer(user):
    role = _value(getattr(user, "role", None))

    return (
        role == "CHIEF_OFFICER"
        or (
            role == "STATION_OFFICER"
            and bool(getattr(user, "is_chief_officer", False))
        )
    )


def _is_station_officer(user):
    return _value(getattr(user, "role", None)) in {
        "STATION_OFFICER",
        "CHIEF_OFFICER",
    }


# ============================================================
# USER DATA SCOPE
# ============================================================

def get_user_scope(user):
    """
    ADMIN:
        All stations.

    STATION_OFFICER / CHIEF_OFFICER:
        Own station.

    INVESTIGATOR:
        FIRs and tasks assigned to that investigator.
    """

    role = _value(getattr(user, "role", None))

    if role == "ADMIN":
        return {"type": "all"}

    if role in {"STATION_OFFICER", "CHIEF_OFFICER"}:
        station_id = getattr(user, "station_id", None)

        if station_id is None:
            raise PermissionError(
                "Station Officer does not have an assigned station."
            )

        return {
            "type": "station",
            "station_id": station_id,
        }

    if role == "INVESTIGATOR":
        user_id = getattr(user, "id", None)

        if user_id is None:
            raise PermissionError(
                "Investigator account does not have a valid user ID."
            )

        return {
            "type": "investigator",
            "user_id": user_id,
        }

    raise PermissionError("Unauthorized user role.")


def get_scoped_firs(db: Session, user):
    scope = get_user_scope(user)

    query = db.query(FIR)

    if scope["type"] == "station":
        query = query.filter(
            FIR.station_id == scope["station_id"]
        )

    elif scope["type"] == "investigator":
        query = query.filter(
            FIR.assigned_to == scope["user_id"]
        )

    return query.order_by(
        FIR.incident_date.asc(),
        FIR.id.asc(),
    ).all()


def get_scoped_tasks(db: Session, user):
    scope = get_user_scope(user)

    query = db.query(Task)

    if scope["type"] == "station":
        query = query.filter(
            Task.assigned_station_id == scope["station_id"]
        )

    elif scope["type"] == "investigator":
        query = query.filter(
            Task.assigned_to == scope["user_id"]
        )

    return query.order_by(
        Task.id.asc()
    ).all()


def get_scoped_case_links(db: Session, user):
    """
    Return only case links for which BOTH FIRs are inside
    the authenticated user's data scope.
    """

    scope = get_user_scope(user)

    first_fir = db.query(FIR.id)
    second_fir = db.query(FIR.id)

    if scope["type"] == "station":
        first_fir = first_fir.filter(
            FIR.station_id == scope["station_id"]
        )

        second_fir = second_fir.filter(
            FIR.station_id == scope["station_id"]
        )

    elif scope["type"] == "investigator":
        first_fir = first_fir.filter(
            FIR.assigned_to == scope["user_id"]
        )

        second_fir = second_fir.filter(
            FIR.assigned_to == scope["user_id"]
        )

    first_ids = first_fir.subquery()
    second_ids = second_fir.subquery()

    return (
        db.query(CaseLink)
        .filter(
            CaseLink.fir_id_1.in_(first_ids),
            CaseLink.fir_id_2.in_(second_ids),
        )
        .order_by(CaseLink.id.desc())
        .all()
    )


def get_scoped_events(db: Session, user):
    scope = get_user_scope(user)

    query = (
        db.query(InvestigationEvent)
        .join(
            FIR,
            FIR.id == InvestigationEvent.fir_id,
        )
    )

    if scope["type"] == "station":
        query = query.filter(
            FIR.station_id == scope["station_id"]
        )

    elif scope["type"] == "investigator":
        query = query.filter(
            FIR.assigned_to == scope["user_id"]
        )

    return query.order_by(
        InvestigationEvent.event_date.asc(),
        InvestigationEvent.id.asc(),
    ).all()


def get_scoped_investigators(db: Session, user):
    """
    ADMIN:
        Active investigators from all stations.

    STATION_OFFICER:
        Active investigators from the officer's station.

    INVESTIGATOR:
        Only the currently authenticated investigator.
    """

    scope = get_user_scope(user)

    query = db.query(User).filter(
        User.is_active.is_(True),
        User.role == "INVESTIGATOR",
    )

    if scope["type"] == "station":
        query = query.filter(
            User.station_id == scope["station_id"]
        )

    elif scope["type"] == "investigator":
        query = query.filter(
            User.id == scope["user_id"]
        )

    return query.order_by(
        User.full_name.asc(),
        User.id.asc(),
    ).all()


def fir_to_dict(fir):
    return {
        "id": fir.id,
        "fir_number": fir.fir_number,
        "title": fir.title,
        "incident_type": fir.incident_type,
        "crime_category": fir.crime_category,
        "incident_date": (
            fir.incident_date.isoformat()
            if fir.incident_date else None
        ),
        "incident_location": fir.incident_location,
        "city": fir.city,
        "district": fir.district,
        "modus_operandi": fir.modus_operandi,
        "status": _value(fir.status),
        "priority": _value(fir.priority),
        "station_id": fir.station_id,
        "assigned_to": fir.assigned_to,
    }


# ============================================================
# MODULE 1: CRIME INFORMATION THEORY
# ============================================================

def calculate_entropy(values):
    cleaned = [
        str(value)
        for value in values
        if value not in (None, "")
    ]

    if not cleaned:
        return 0.0

    counts = Counter(cleaned)
    total = len(cleaned)

    entropy = 0.0

    for count in counts.values():
        probability = count / total
        entropy -= probability * log2(probability)

    return round(entropy, 6)


def calculate_joint_entropy(x_values, y_values):
    pairs = [
        (str(x), str(y))
        for x, y in zip(x_values, y_values)
        if x not in (None, "") and y not in (None, "")
    ]

    if not pairs:
        return 0.0

    counts = Counter(pairs)
    total = len(pairs)

    result = 0.0

    for count in counts.values():
        probability = count / total
        result -= probability * log2(probability)

    return round(result, 6)


def calculate_conditional_entropy(x_values, y_values):
    """Calculate H(Y|X)."""

    pairs = [
        (str(x), str(y))
        for x, y in zip(x_values, y_values)
        if x not in (None, "") and y not in (None, "")
    ]

    if not pairs:
        return 0.0

    grouped = defaultdict(list)

    for x, y in pairs:
        grouped[x].append(y)

    total = len(pairs)
    result = 0.0

    for group in grouped.values():
        result += (
            len(group) / total
        ) * calculate_entropy(group)

    return round(result, 6)


def calculate_information_gain(target_values, feature_values):
    """Information Gain = H(Target) - H(Target | Feature)."""

    pairs = [
        (feature, target)
        for feature, target in zip(feature_values, target_values)
        if feature not in (None, "") and target not in (None, "")
    ]

    if not pairs:
        return 0.0

    features = [item[0] for item in pairs]
    targets = [item[1] for item in pairs]

    target_entropy = calculate_entropy(targets)

    conditional = calculate_conditional_entropy(
        features,
        targets,
    )

    return round(
        max(0.0, target_entropy - conditional),
        6,
    )


def calculate_mutual_information(x_values, y_values):
    pairs = [
        (x, y)
        for x, y in zip(x_values, y_values)
        if x not in (None, "") and y not in (None, "")
    ]

    if not pairs:
        return 0.0

    x_clean = [item[0] for item in pairs]
    y_clean = [item[1] for item in pairs]

    result = (
        calculate_entropy(x_clean)
        + calculate_entropy(y_clean)
        - calculate_joint_entropy(x_clean, y_clean)
    )

    return round(max(0.0, result), 6)


def crime_information_analysis(db: Session, user):
    """
    Analyze FIR attributes against FIR status.
    """

    firs = get_scoped_firs(db, user)

    if not firs:
        return {
            "status": "insufficient_data",
            "message": (
                "No FIR records are available in your access scope."
            ),
            "total_records": 0,
            "target": "FIR status",
            "method": "Shannon Entropy and Information Gain",
            "features": [],
        }

    feature_names = [
        "incident_type",
        "crime_category",
        "city",
        "district",
        "priority",
        "modus_operandi",
    ]

    results = []

    for feature_name in feature_names:
        feature_values = []
        target_values = []

        for fir in firs:
            feature_value = getattr(
                fir,
                feature_name,
                None,
            )

            target_value = _value(
                getattr(fir, "status", None)
            )

            if feature_value in (None, ""):
                continue

            if target_value in (None, ""):
                continue

            feature_values.append(str(feature_value))
            target_values.append(str(target_value))

        if len(feature_values) < 2:
            results.append({
                "feature": feature_name,
                "records": len(feature_values),
                "entropy": 0.0,
                "information_gain": 0.0,
                "mutual_information": 0.0,
                "status": "insufficient_data",
            })
            continue

        results.append({
            "feature": feature_name,
            "records": len(feature_values),
            "entropy": calculate_entropy(feature_values),
            "information_gain": calculate_information_gain(
                target_values,
                feature_values,
            ),
            "mutual_information": calculate_mutual_information(
                feature_values,
                target_values,
            ),
            "status": "calculated",
        })

    results.sort(
        key=lambda item: item["information_gain"],
        reverse=True,
    )

    return {
        "status": "success",
        "total_records": len(firs),
        "target": "FIR status",
        "method": "Shannon Entropy and Information Gain",
        "features": results,
    }


# ============================================================
# MODULE 2: EXPLAINABLE CRIME INTELLIGENCE
# ============================================================

def explain_case_links(db: Session, user):
    """
    Return scoped candidate case links.

    This function reports stored scores and explanations.
    It does not calculate or claim SHAP/LIME values.
    """

    import json

    links = get_scoped_case_links(db, user)

    results = []

    for link in links:
        explanation = getattr(
            link,
            "explanation",
            None,
        )

        if isinstance(explanation, str):
            try:
                explanation = json.loads(explanation)

            except (ValueError, TypeError):
                explanation = {
                    "text": explanation,
                }

        if not isinstance(explanation, (dict, list)):
            explanation = {}

        matched = getattr(
            link,
            "matched_attributes",
            None,
        )

        different = getattr(
            link,
            "different_attributes",
            None,
        )

        missing = getattr(
            link,
            "missing_attributes",
            None,
        )

        results.append({
            "link_id": link.id,
            "fir_id_1": link.fir_id_1,
            "fir_id_2": link.fir_id_2,

            "math_score": (
                _number(link.math_score)
                if link.math_score is not None
                else None
            ),

            "ml_score": (
                _number(link.ml_score)
                if link.ml_score is not None
                else None
            ),

            "final_review_score": (
                _number(link.final_review_score)
                if link.final_review_score is not None
                else None
            ),

            "review_status": _value(link.review_status),

            "matched_attributes": matched or [],
            "different_attributes": different or [],
            "missing_attributes": missing or [],

            "explanation": explanation,

            "ml_model_version": getattr(
                link,
                "ml_model_version",
                None,
            ),

            "human_review_required": True,
        })

    return {
        "status": (
            "success"
            if results
            else "insufficient_data"
        ),

        "total_links": len(results),
        "links": results,

        "notice": (
            "Stored case-link scores are decision-support information. "
            "Authorized human review is required. SHAP/LIME feature "
            "attributions are not inferred from stored scores."
        ),
    }


# ============================================================
# MODULE 3: SEQUENTIAL PATTERN ANALYSIS
# ============================================================

def prefixspan_patterns(
    sequences,
    min_support=10,
    max_pattern_length=5,
):
    """
    PrefixSpan-style sequential pattern mining.

    Support:
        Number of distinct FIR sequences containing a pattern.

    Confidence:
        Support of complete pattern / support of its prefix.
    """

    if not isinstance(min_support, int) or min_support < 1:
        raise ValueError(
            "Minimum support must be a positive integer."
        )

    if (
        not isinstance(max_pattern_length, int)
        or max_pattern_length < 1
    ):
        raise ValueError(
            "Maximum pattern length must be a positive integer."
        )

    projected = [
        list(sequence)
        for sequence in sequences
        if sequence
    ]

    total_sequences = len(projected)

    if not projected or min_support > total_sequences:
        return []

    patterns = []
    support_lookup = {}

    def mine(prefix, database):

        item_counts = Counter()

        for sequence in database:
            seen_items = set()

            for item in sequence:
                if item in seen_items:
                    continue

                item_counts[item] += 1
                seen_items.add(item)

        frequent_items = sorted(
            [
                (item, support)
                for item, support in item_counts.items()
                if support >= min_support
            ],
            key=lambda item: (-item[1], item[0]),
        )

        for item, support in frequent_items:

            new_prefix = prefix + [item]
            prefix_key = tuple(new_prefix)

            support_lookup[prefix_key] = support

            patterns.append({
                "pattern": list(new_prefix),
                "support": support,
            })

            if len(new_prefix) >= max_pattern_length:
                continue

            new_database = []

            for sequence in database:

                try:
                    index = sequence.index(item)

                except ValueError:
                    continue

                suffix = sequence[index + 1:]

                if suffix:
                    new_database.append(suffix)

            if new_database:
                mine(new_prefix, new_database)

    mine([], projected)

    results = []

    for item in patterns:

        pattern = item["pattern"]
        support = item["support"]
        length = len(pattern)

        if length >= 2:
            prefix_key = tuple(pattern[:-1])

            antecedent_support = support_lookup.get(
                prefix_key
            )

            confidence = (
                support / antecedent_support
                if antecedent_support
                else None
            )

        else:
            confidence = None

        if length == 1:
            pattern_type = "SINGLE_EVENT"
        elif length == 2:
            pattern_type = "MULTI_EVENT"
        else:
            pattern_type = "EXTENDED_PATTERN"

        support_rate = (
            support / total_sequences
            if total_sequences
            else 0.0
        )

        results.append({
            "pattern": pattern,
            "pattern_text": " → ".join(pattern),
            "support": support,
            "support_rate": round(support_rate, 4),
            "support_percentage": round(
                support_rate * 100,
                2,
            ),
            "confidence": (
                round(confidence, 4)
                if confidence is not None
                else None
            ),
            "confidence_percentage": (
                round(confidence * 100, 2)
                if confidence is not None
                else None
            ),
            "length": length,
            "pattern_type": pattern_type,
        })

    results.sort(
        key=lambda item: (
            -item["support"],
            -item["length"],
            item["pattern_text"],
        )
    )

    return results


def sequential_pattern_analysis(
    db: Session,
    user,
    min_support=10,
    max_pattern_length=5,
):
    """
    Build chronological event sequences per FIR.
    """

    if (
        not isinstance(min_support, int)
        or min_support < 1
    ):
        raise ValueError(
            "Minimum support must be a positive integer."
        )

    if (
        not isinstance(max_pattern_length, int)
        or max_pattern_length < 1
    ):
        raise ValueError(
            "Maximum pattern length must be a positive integer."
        )

    events = get_scoped_events(db, user)

    if not events:
        return {
            "status": "insufficient_data",
            "message": (
                "No investigation events are available "
                "in your access scope."
            ),
            "sequence_count": 0,
            "total_events": 0,
            "minimum_support": min_support,
            "max_pattern_length": max_pattern_length,
            "sequence_source": (
                "InvestigationEvent.event_type"
            ),
            "patterns": [],
            "pattern_summary": {
                "total_patterns": 0,
                "single_event_patterns": 0,
                "multi_event_patterns": 0,
                "extended_patterns": 0,
            },
        }

    grouped = defaultdict(list)

    for event in events:
        event_type = getattr(
            event,
            "event_type",
            None,
        )

        if event_type in (None, ""):
            continue

        grouped[event.fir_id].append(event)

    sequences = []

    for fir_id, fir_events in grouped.items():

        fir_events.sort(
            key=lambda event: (
                _datetime_key(event.event_date),
                event.id,
            )
        )

        sequence = [
            str(event.event_type).strip().upper()
            for event in fir_events
            if event.event_type not in (None, "")
        ]

        if sequence:
            sequences.append(sequence)

    if not sequences:
        return {
            "status": "insufficient_data",
            "message": (
                "No valid event sequences could be constructed."
            ),
            "sequence_count": 0,
            "total_events": len(events),
            "minimum_support": min_support,
            "max_pattern_length": max_pattern_length,
            "sequence_source": (
                "InvestigationEvent.event_type ordered by event_date"
            ),
            "patterns": [],
            "pattern_summary": {
                "total_patterns": 0,
                "single_event_patterns": 0,
                "multi_event_patterns": 0,
                "extended_patterns": 0,
            },
        }

    patterns = prefixspan_patterns(
        sequences=sequences,
        min_support=min_support,
        max_pattern_length=max_pattern_length,
    )

    single_count = sum(
        1 for item in patterns
        if item["pattern_type"] == "SINGLE_EVENT"
    )

    multi_count = sum(
        1 for item in patterns
        if item["pattern_type"] == "MULTI_EVENT"
    )

    extended_count = sum(
        1 for item in patterns
        if item["pattern_type"] == "EXTENDED_PATTERN"
    )

    return {
        "status": (
            "success"
            if patterns
            else "insufficient_data"
        ),
        "sequence_count": len(sequences),
        "total_events": len(events),
        "minimum_support": min_support,
        "max_pattern_length": max_pattern_length,
        "sequence_source": (
            "InvestigationEvent.event_type ordered by "
            "event_date and event id"
        ),
        "patterns": patterns,
        "pattern_summary": {
            "total_patterns": len(patterns),
            "single_event_patterns": single_count,
            "multi_event_patterns": multi_count,
            "extended_patterns": extended_count,
        },
        "method": "PrefixSpan-style Sequential Pattern Mining",
        "support_definition": (
            "Number of distinct FIR sequences containing "
            "the complete ordered pattern."
        ),
        "confidence_definition": (
            "Support of the complete pattern divided by "
            "support of its prefix. Not applicable to "
            "single-event patterns."
        ),
        "notice": (
            "Patterns describe recorded database event sequences. "
            "They do not independently establish causation, "
            "criminal activity or investigative effectiveness."
        ),
    }


# ============================================================
# MODULE 4: RESOURCE ALLOCATION
# ============================================================

def investigator_workload_analysis(db: Session, user):

    tasks = get_scoped_tasks(db, user)

    investigator_records = get_scoped_investigators(
        db,
        user,
    )

    names = {
        investigator.id: investigator.full_name
        for investigator in investigator_records
    }

    now = datetime.now()

    workload = defaultdict(lambda: {
        "total_tasks": 0,
        "active_tasks": 0,
        "completed_tasks": 0,
        "high_priority_tasks": 0,
        "unassigned_tasks": 0,
        "overdue_tasks": 0,
    })

    for investigator in investigator_records:
        workload[investigator.id]

    for task in tasks:

        assigned_to = getattr(task, "assigned_to", None)

        if assigned_to is None:
            item = workload["unassigned"]
            item["total_tasks"] += 1
            item["unassigned_tasks"] += 1
        else:
            item = workload[assigned_to]
            item["total_tasks"] += 1

        status_value = _value(task.status)

        if status_value == "COMPLETED":
            item["completed_tasks"] += 1

        elif status_value not in {"CANCELLED", "CLOSED"}:
            item["active_tasks"] += 1

            due_date = getattr(task, "due_date", None)

            if isinstance(due_date, datetime):
                due = _datetime_key(due_date)

                if due < now:
                    item["overdue_tasks"] += 1

        priority = _value(task.priority)

        if priority in {"HIGH", "URGENT", "CRITICAL"}:
            item["high_priority_tasks"] += 1

    results = []

    for investigator_id, values in workload.items():

        is_unassigned = investigator_id == "unassigned"

        results.append({
            "investigator_id": (
                None if is_unassigned else investigator_id
            ),
            "investigator_name": (
                "Unassigned"
                if is_unassigned
                else names.get(investigator_id, "Investigator")
            ),
            **values,
        })

    results.sort(
        key=lambda item: (
            item["active_tasks"],
            item["high_priority_tasks"],
            item["total_tasks"],
        ),
        reverse=True,
    )

    return {
        "status": "success",
        "total_tasks": len(tasks),
        "total_investigators": len(investigator_records),
        "workload": results,
        "method": (
            "Active task count, overdue tasks and "
            "priority distribution"
        ),
    }


def recommend_task_allocation(
    db: Session,
    user,
    max_tasks_per_investigator=10,
    priority_weight=0.60,
    deadline_weight=0.40,
    persist=False,
    allocation_strategy="balanced",
):
    """
    Capacity-constrained minimum-cost bipartite matching.

    Hard constraints:
      - Only ADMIN and STATION_OFFICER can generate recommendations.
      - Investigator must be active.
      - Investigator and task must belong to the same station.
      - Task must be unassigned and in CREATED status.
      - Task must not be pending review or rejected.
      - Investigator capacity must not be exceeded.

    Persistence:
      - Creates one AllocationRun.
      - Saves recommendations as PENDING.
      - Does not automatically assign any task.
    """

    # --------------------------------------------------------
    # 1. AUTHORIZATION
    # --------------------------------------------------------

    scope = get_user_scope(user)

    if scope["type"] == "investigator":
        raise PermissionError(
            "Only Admin or Station Officer can generate "
            "task allocation recommendations."
        )

    if scope["type"] not in {"all", "station"}:
        raise PermissionError(
            "Unauthorized access to resource allocation."
        )

    # --------------------------------------------------------
    # 2. VALIDATE INPUT CRITERIA
    # --------------------------------------------------------

    try:
        capacity = int(max_tasks_per_investigator)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            "Maximum tasks per investigator must be an integer."
        )

    if capacity < 1:
        raise ValueError(
            "Capacity must be at least 1."
        )

    priority_weight = _number(priority_weight, None)
    deadline_weight = _number(deadline_weight, None)

    if (
        priority_weight is None
        or deadline_weight is None
        or priority_weight < 0
        or deadline_weight < 0
        or priority_weight + deadline_weight <= 0
    ):
        raise ValueError(
            "Allocation weights must be non-negative and "
            "their total must be greater than zero."
        )

    weight_total = priority_weight + deadline_weight

    priority_weight /= weight_total
    deadline_weight /= weight_total

    allocation_strategy = str(
        allocation_strategy or "balanced"
    ).strip().upper()

    if allocation_strategy not in {
        "BALANCED",
        "PRIORITY",
        "DEADLINE",
    }:
        allocation_strategy = "BALANCED"

    # --------------------------------------------------------
    # 3. FETCH SCOPE-BASED DATA
    # --------------------------------------------------------

    tasks = get_scoped_tasks(db, user)

    investigators = get_scoped_investigators(
        db,
        user,
    )

    now = datetime.now()

    investigator_map = {
        item.id: item
        for item in investigators
        if getattr(item, "is_active", False)
        and _value(getattr(item, "role", None)) == "INVESTIGATOR"
    }

    # --------------------------------------------------------
    # 4. CALCULATE CURRENT WORKLOAD
    # --------------------------------------------------------

    current_load = {
        investigator_id: 0
        for investigator_id in investigator_map
    }

    for task in tasks:

        assigned_id = getattr(
            task,
            "assigned_to",
            None,
        )

        if assigned_id not in current_load:
            continue

        if _is_active_task(task):
            current_load[assigned_id] += 1

    # --------------------------------------------------------
    # 5. IDENTIFY ELIGIBLE UNASSIGNED TASKS
    # --------------------------------------------------------

    pending_tasks = []

    for task in tasks:

        if getattr(task, "assigned_to", None) is not None:
            continue

        if _value(getattr(task, "status", None)) != "CREATED":
            continue

        generation_status = _value(
            getattr(task, "generation_status", None)
        )

        if generation_status in {
            "PENDING_REVIEW",
            "REJECTED",
        }:
            continue

        if generation_status not in {
            None,
            "",
            "APPROVED",
        }:
            continue

        pending_tasks.append(task)

    pending_tasks.sort(
        key=lambda item: item.id
    )

    # --------------------------------------------------------
    # 6. TASK PRIORITY SCORING
    # --------------------------------------------------------

    def priority_score(task):

        return {
            "URGENT": 100,
            "CRITICAL": 100,
            "HIGH": 80,
            "MEDIUM": 55,
            "LOW": 30,
        }.get(
            _value(getattr(task, "priority", None)),
            30,
        )

    # --------------------------------------------------------
    # 7. DEADLINE URGENCY SCORING
    # --------------------------------------------------------

    def deadline_score(task):

        due = getattr(task, "due_date", None)

        if not isinstance(due, datetime):
            return 0

        if due.tzinfo is not None:
            comparison_now = datetime.now(due.tzinfo)
        else:
            comparison_now = now

        days = (
            due - comparison_now
        ).total_seconds() / 86400

        if days <= 0:
            return 100
        if days <= 1:
            return 90
        if days <= 3:
            return 75
        if days <= 7:
            return 60
        if days <= 14:
            return 40

        return 20

    def calculate_task_score(task):

        p_score = priority_score(task)
        d_score = deadline_score(task)

        if allocation_strategy == "PRIORITY":
            return float(p_score)

        if allocation_strategy == "DEADLINE":
            return float(d_score)

        return (
            priority_weight * p_score
            + deadline_weight * d_score
        )

    # --------------------------------------------------------
    # 8. CREATE INVESTIGATOR CAPACITY SLOTS
    # --------------------------------------------------------

    slots = []

    for investigator_id, investigator in investigator_map.items():

        remaining = max(
            0,
            capacity - current_load[investigator_id],
        )

        for slot_number in range(remaining):

            slots.append({
                "investigator_id": investigator_id,
                "investigator": investigator,
                "slot_number": slot_number,
            })

    # --------------------------------------------------------
    # 9. BUILD RESIDUAL GRAPH
    # --------------------------------------------------------

    node_source = 0
    task_start = 1
    slot_start = task_start + len(pending_tasks)
    node_sink = slot_start + len(slots)

    graph = [
        []
        for _ in range(node_sink + 1)
    ]

    def add_edge(source, target, edge_capacity, cost):

        forward = [
            target,
            len(graph[target]),
            edge_capacity,
            cost,
        ]

        reverse = [
            source,
            len(graph[source]),
            0,
            -cost,
        ]

        graph[source].append(forward)
        graph[target].append(reverse)

        return forward

    # Source -> Tasks
    for task_index in range(len(pending_tasks)):

        add_edge(
            node_source,
            task_start + task_index,
            1,
            0,
        )

    # Investigator slots -> Sink
    for slot_index in range(len(slots)):

        add_edge(
            slot_start + slot_index,
            node_sink,
            1,
            0,
        )

    assignment_edges = []

    # --------------------------------------------------------
    # 10. CONNECT TASKS TO ELIGIBLE INVESTIGATOR SLOTS
    # --------------------------------------------------------

    for task_index, task in enumerate(pending_tasks):

        task_node = task_start + task_index

        station_id = getattr(
            task,
            "assigned_station_id",
            None,
        )

        task_score = calculate_task_score(task)

        for slot_index, slot in enumerate(slots):

            investigator = slot["investigator"]

            # Hard same-station constraint.
            if investigator.station_id != station_id:
                continue

            investigator_id = investigator.id

            existing_load = current_load[investigator_id]

            projected_load = (
                existing_load + slot["slot_number"]
            )

            load_ratio = min(
                1.0,
                projected_load / capacity,
            )

            # Lower cost is preferred.
            cost = int(
                100000
                - task_score * 700
                + load_ratio * 30000
                + slot["slot_number"] * 100
            )

            edge = add_edge(
                task_node,
                slot_start + slot_index,
                1,
                cost,
            )

            assignment_edges.append({
                "task": task,
                "slot": slot,
                "edge": edge,
                "cost": cost,
                "task_score": task_score,
                "load_ratio": load_ratio,
            })

    # --------------------------------------------------------
    # 11. SUCCESSIVE SHORTEST AUGMENTING PATHS
    # --------------------------------------------------------

    flow = 0
    total_cost = 0

    while True:

        distance = [
            float("inf")
            for _ in range(len(graph))
        ]

        previous_node = [
            -1
            for _ in range(len(graph))
        ]

        previous_edge = [
            -1
            for _ in range(len(graph))
        ]

        distance[node_source] = 0

        # Bellman-Ford shortest path.
        for _ in range(len(graph) - 1):

            changed = False

            for node in range(len(graph)):

                if distance[node] == float("inf"):
                    continue

                for edge_index, edge in enumerate(graph[node]):

                    target = edge[0]
                    edge_capacity = edge[2]
                    edge_cost = edge[3]

                    if edge_capacity <= 0:
                        continue

                    candidate = (
                        distance[node] + edge_cost
                    )

                    if candidate < distance[target]:

                        distance[target] = candidate
                        previous_node[target] = node
                        previous_edge[target] = edge_index

                        changed = True

            if not changed:
                break

        if previous_node[node_sink] == -1:
            break

        # Update residual capacities.
        node = node_sink

        while node != node_source:

            parent = previous_node[node]
            edge_index = previous_edge[node]

            edge = graph[parent][edge_index]

            edge[2] -= 1

            reverse_edge = graph[node][edge[1]]
            reverse_edge[2] += 1

            node = parent

        flow += 1
        total_cost += distance[node_sink]

    # --------------------------------------------------------
    # 12. EXTRACT FINAL MATCHED RECOMMENDATIONS
    # --------------------------------------------------------

    recommendations = []

    assigned_task_ids = set()

    planned_load = dict(current_load)

    for item in assignment_edges:

        # A selected forward edge has zero remaining capacity.
        if item["edge"][2] != 0:
            continue

        task = item["task"]
        slot = item["slot"]
        investigator = slot["investigator"]

        assigned_task_ids.add(task.id)

        planned_load[investigator.id] += 1

        reasons = [
            "Investigator is active.",
            "Investigator belongs to the task's assigned station.",
            (
                f"Existing active workload: "
                f"{current_load[investigator.id]}."
            ),
            (
                f"Projected workload: "
                f"{planned_load[investigator.id]}/{capacity}."
            ),
        ]

        if priority_score(task) >= 80:
            reasons.append("High-priority task.")

        if deadline_score(task) >= 75:
            reasons.append("Deadline is near or overdue.")

        recommendations.append({

            "task_id": task.id,

            "task_title": task.task_title,

            "assigned_station_id": task.assigned_station_id,

            "recommended_investigator_id": investigator.id,

            "recommended_investigator_name": investigator.full_name,

            "priority": _value(task.priority),

            "due_date": (
                task.due_date.isoformat()
                if task.due_date
                else None
            ),

            "compatibility_score": round(
                item["task_score"]
                * (1 - item["load_ratio"] * 0.25),
                4,
            ),

            "recommendation_reason": " ".join(reasons),

            "current_active_workload": (
                current_load[investigator.id]
            ),

            "projected_workload": (
                planned_load[investigator.id]
            ),

            "capacity": capacity,

            "decision_status": "PENDING",
        })

    # --------------------------------------------------------
    # 13. IDENTIFY UNALLOCATED TASKS
    # --------------------------------------------------------

    skipped = []

    for task in pending_tasks:

        if task.id in assigned_task_ids:
            continue

        skipped.append({
            "task_id": task.id,
            "task_title": task.task_title,
            "reason": (
                "No eligible investigator with remaining "
                "capacity was found at the task's station."
            ),
        })

    # --------------------------------------------------------
    # 14. SAVE ALLOCATION RUN AND RECOMMENDATIONS
    # --------------------------------------------------------

    allocation_run = None

    if persist and recommendations:

        station_id = (
            scope["station_id"]
            if scope["type"] == "station"
            else None
        )

        allocation_run = AllocationRun(
            station_id=station_id,
            created_by=user.id,
            strategy=allocation_strategy,
            run_status="COMPLETED",

            configuration={
                "max_tasks_per_investigator": capacity,
                "priority_weight": round(priority_weight, 4),
                "deadline_weight": round(deadline_weight, 4),
                "scope": scope["type"],
                "allocation_strategy": allocation_strategy,
                "algorithm": (
                    "MIN_COST_MAXIMUM_BIPARTITE_MATCHING"
                ),
            },

            result_summary={
                "method": (
                    "capacity_constrained_min_cost_bipartite_matching"
                ),
                "recommendations_count": len(recommendations),
                "skipped_tasks_count": len(skipped),
                "total_pending_tasks": len(pending_tasks),
                "total_flow": flow,
                "total_cost": total_cost,
                "final_workload": {
                    str(key): value
                    for key, value in planned_load.items()
                },
            },

            total_tasks=len(pending_tasks),
            recommended_tasks=len(recommendations),
            unallocated_tasks=len(skipped),
        )

        db.add(allocation_run)
        db.flush()

        for recommendation in recommendations:

            allocation_record = AllocationRecommendation(
                allocation_run_id=allocation_run.id,
                task_id=recommendation["task_id"],

                recommended_investigator_id=(
                    recommendation["recommended_investigator_id"]
                ),

                compatibility_score=(
                    recommendation["compatibility_score"]
                ),

                recommendation_reason=(
                    recommendation["recommendation_reason"]
                ),

                decision_status="PENDING",
            )

            db.add(allocation_record)
            db.flush()

            recommendation["recommendation_id"] = (
                allocation_record.id
            )

        db.commit()

    elif persist:
        # No recommendation was generated.
        # No empty allocation run is created.
        allocation_run = None

    # --------------------------------------------------------
    # 15. FINAL RESPONSE
    # --------------------------------------------------------

    return {
        "status": "success",

        "allocation_run_id": (
            allocation_run.id
            if allocation_run is not None
            else None
        ),

        "persistence_status": (
            "SAVED_PENDING_APPROVAL"
            if allocation_run is not None
            else (
                "NO_RECOMMENDATIONS"
                if persist
                else "PREVIEW_ONLY"
            )
        ),

        "method": (
            "capacity_constrained_min_cost_bipartite_matching"
        ),

        "algorithm": (
            "MIN_COST_MAXIMUM_BIPARTITE_MATCHING"
        ),

        "objective": (
            "Maximize feasible recommendations while respecting "
            "station eligibility and investigator capacity, then "
            "minimize weighted priority, deadline and workload cost."
        ),

        "total_pending_tasks": len(pending_tasks),

        "recommendations_count": len(recommendations),

        "assignments": recommendations,

        "recommendations": recommendations,

        "skipped_tasks": skipped,

        "skipped_tasks_count": len(skipped),

        "total_flow": flow,

        "total_cost": total_cost,

        "final_workload": {
            str(key): value
            for key, value in planned_load.items()
        },

        "capacity_per_investigator": capacity,

        "weights": {
            "priority": round(priority_weight, 4),
            "deadline": round(deadline_weight, 4),
        },

        "allocation_strategy": allocation_strategy,

        "approval_required": True,

        "note": (
            "Recommendations are advisory. No task assignment "
            "was changed. An authorized officer must approve "
            "each recommendation before assignment."
        ),
    }


# ============================================================
# MODULE 5: INVESTIGATION PROCESS MINING
# ============================================================

def investigation_process_analysis(db: Session, user):

    events = get_scoped_events(db, user)

    if not events:
        return {
            "status": "insufficient_data",
            "message": (
                "No investigation event history is available."
            ),
            "total_events": 0,
            "activities": [],
            "process_flow": [],
            "transitions": [],
            "bottlenecks": [],
            "conformance": {
                "status": "not_available",
                "reason": (
                    "No reference process model was supplied."
                ),
            },
            "events": [],
            "case_durations": [],
            "average_duration_days": None,
        }

    activity_counts = Counter()
    case_events = defaultdict(list)
    transitions = Counter()

    event_rows = []

    for event in events:

        event_type = (
            _value(event.event_type)
            or "UNSPECIFIED"
        )

        activity_counts[event_type] += 1
        case_events[event.fir_id].append(event)

        event_rows.append({
            "event_id": event.id,
            "fir_id": event.fir_id,
            "event_type": event_type,
            "title": getattr(event, "title", None),
            "description": getattr(event, "description", None),

            "event_date": (
                event.event_date.isoformat()
                if event.event_date else None
            ),

            "created_by": getattr(
                event,
                "created_by",
                None,
            ),
        })

    durations = []

    for fir_id, items in case_events.items():

        items.sort(
            key=lambda item: (
                _datetime_key(item.event_date),
                item.id,
            )
        )

        for first, second in zip(items, items[1:]):

            first_type = (
                _value(first.event_type)
                or "UNSPECIFIED"
            )

            second_type = (
                _value(second.event_type)
                or "UNSPECIFIED"
            )

            transitions[
                (first_type, second_type)
            ] += 1

        valid_dates = [
            _datetime_key(item.event_date)
            for item in items
            if item.event_date is not None
        ]

        if len(valid_dates) >= 2:

            duration_days = max(
                0.0,
                (
                    max(valid_dates) - min(valid_dates)
                ).total_seconds() / 86400,
            )

            durations.append({
                "fir_id": fir_id,
                "duration_days": round(duration_days, 2),
                "event_count": len(items),
            })

    average_duration = (
        statistics.mean(
            item["duration_days"]
            for item in durations
        )
        if durations
        else None
    )

    activity_results = [
        {
            "activity": activity,
            "count": count,
        }
        for activity, count in activity_counts.most_common()
    ]

    transition_results = [
        {
            "from": pair[0],
            "to": pair[1],
            "count": count,
        }
        for pair, count in transitions.most_common()
    ]

    bottlenecks = [
        {
            "activity": item["activity"],
            "event_count": item["count"],
            "interpretation": (
                "Frequently recorded activity; frequency alone "
                "does not prove an operational delay."
            ),
        }
        for item in activity_results[:5]
    ]

    return {
        "status": "success",
        "total_events": len(events),
        "total_cases_with_events": len(case_events),
        "activities": activity_results,
        "process_flow": transition_results,
        "transitions": transition_results,
        "bottlenecks": bottlenecks,

        "conformance": {
            "status": "not_available",
            "reason": (
                "A verified reference process model is required "
                "for formal conformance checking."
            ),
        },

        "events": event_rows,
        "case_durations": durations,

        "average_duration_days": (
            round(average_duration, 2)
            if average_duration is not None
            else None
        ),

        "notice": (
            "Activity frequency and event intervals are descriptive. "
            "They do not independently establish delay or misconduct."
        ),
    }


# ============================================================
# MODULE 6: MONTE CARLO SIMULATION
# ============================================================

def monte_carlo_workload_simulation(
    db: Session,
    user,
    simulations=5000,
    iterations=None,
    additional_tasks=0,
    average_task_days=3.0,
    deadline_days=30.0,
    seed=None,
    duration_variation_percent=30.0,
    availability_by_investigator=None,
):
    """
    Monte Carlo simulation.

    No database records are modified.
    """

    if iterations is not None:
        simulations = iterations

    if (
        not isinstance(simulations, int)
        or not 100 <= simulations <= 100000
    ):
        raise ValueError(
            "Simulations must be between 100 and 100000."
        )

    if (
        not isinstance(additional_tasks, int)
        or additional_tasks < 0
    ):
        raise ValueError(
            "Additional task count must be non-negative."
        )

    average_task_days = _number(average_task_days, None)
    deadline_days = _number(deadline_days, None)
    variation = _number(duration_variation_percent, None)

    if average_task_days is None or average_task_days <= 0:
        raise ValueError(
            "Average task duration must be positive."
        )

    if deadline_days is None or deadline_days <= 0:
        raise ValueError(
            "Deadline must be positive."
        )

    if variation is None or not 0 <= variation <= 200:
        raise ValueError(
            "Duration variation must be between 0 and 200."
        )

    availability_by_investigator = (
        availability_by_investigator or {}
    )

    normalized_availability = {}

    for key, probability in availability_by_investigator.items():

        probability = _number(probability, None)

        if (
            probability is None
            or not 0.05 <= probability <= 1
        ):
            raise ValueError(
                "Investigator availability must be between 0.05 and 1.0."
            )

        try:
            normalized_availability[int(key)] = probability
        except (TypeError, ValueError):
            raise ValueError(
                "Investigator availability keys must be user IDs."
            )

    tasks = [
        task
        for task in get_scoped_tasks(db, user)
        if _is_active_task(task)
    ]

    queues = defaultdict(list)

    for task in tasks:

        investigator_id = getattr(
            task,
            "assigned_to",
            None,
        )

        queue_key = (
            investigator_id
            if investigator_id is not None
            else "UNASSIGNED"
        )

        queues[queue_key].append(task)

    if additional_tasks:
        queues["ADDITIONAL_UNASSIGNED"].extend(
            [None] * additional_tasks
        )

    rng = random.Random(seed)

    def sample_duration(task):

        if task is not None:

            low = _number(
                getattr(task, "min_duration_days", None),
                None,
            )

            mode = _number(
                getattr(task, "estimated_duration_days", None),
                None,
            )

            high = _number(
                getattr(task, "max_duration_days", None),
                None,
            )

            if (
                low is not None
                and mode is not None
                and high is not None
                and 0 < low <= mode <= high
            ):

                if low == high:
                    return low

                return rng.triangular(
                    low,
                    high,
                    mode,
                )

            if mode is not None and mode > 0:
                return mode

        spread = variation / 100.0

        low = max(
            0.01,
            average_task_days * (1 - spread),
        )

        high = average_task_days * (1 + spread)

        if abs(high - low) < 1e-9:
            return average_task_days

        return rng.triangular(
            low,
            high,
            average_task_days,
        )

    def apply_availability(work_days, probability):

        whole_days = int(work_days)
        fraction = work_days - whole_days

        calendar_days = 0.0

        for _ in range(whole_days):

            attempts = 1

            while rng.random() > probability:
                attempts += 1

            calendar_days += attempts

        if fraction > 0:

            attempts = 1

            while rng.random() > probability:
                attempts += 1

            calendar_days += fraction * attempts

        return calendar_days

    project_totals = []
    queue_samples = defaultdict(list)

    for _ in range(simulations):

        completion_times = {}

        for queue_key, queue_tasks in queues.items():

            if queue_key in {
                "UNASSIGNED",
                "ADDITIONAL_UNASSIGNED",
            }:
                availability = 1.0

            else:
                availability = normalized_availability.get(
                    int(queue_key),
                    1.0,
                )

            queue_total = 0.0

            for task in queue_tasks:

                duration = sample_duration(task)

                queue_total += apply_availability(
                    duration,
                    availability,
                )

            completion_times[str(queue_key)] = queue_total

            queue_samples[str(queue_key)].append(
                queue_total
            )

        project_totals.append(
            max(completion_times.values(), default=0.0)
        )

    project_totals.sort()

    def percentile(values, fraction):

        if not values:
            return 0.0

        index = int(
            (len(values) - 1) * fraction
        )

        return values[index]

    mean_days = (
        statistics.mean(project_totals)
        if project_totals
        else 0.0
    )

    median_days = percentile(project_totals, 0.50)
    p80_days = percentile(project_totals, 0.80)
    p90_days = percentile(project_totals, 0.90)
    p95_days = percentile(project_totals, 0.95)

    on_time_probability = (
        sum(
            value <= deadline_days
            for value in project_totals
        ) / simulations
    )

    risk_level = (
        "LOW"
        if on_time_probability >= 0.80
        else "MODERATE"
        if on_time_probability >= 0.50
        else "HIGH"
    )

    bucket_count = 10
    maximum = max(project_totals, default=0.0)

    distribution = []

    if maximum > 0:

        width = maximum / bucket_count

        for index in range(bucket_count):

            lower = index * width
            upper = (index + 1) * width

            count = sum(
                (
                    lower <= value < upper
                    or (
                        index == bucket_count - 1
                        and value <= upper
                    )
                )
                for value in project_totals
            )

            distribution.append({
                "range_start_days": round(lower, 2),
                "range_end_days": round(upper, 2),
                "count": count,
            })

    else:

        distribution.append({
            "range_start_days": 0,
            "range_end_days": 0,
            "count": simulations,
        })

    investigator_results = []

    for queue_key, samples in queue_samples.items():

        if queue_key in {
            "UNASSIGNED",
            "ADDITIONAL_UNASSIGNED",
        }:

            label = queue_key
            availability = 1.0

        else:

            label = f"INVESTIGATOR_{queue_key}"

            availability = normalized_availability.get(
                int(queue_key),
                1.0,
            )

        investigator_results.append({
            "queue": label,
            "availability_probability": availability,
            "mean_completion_days": round(
                statistics.mean(samples)
                if samples
                else 0.0,
                2,
            ),
            "p90_completion_days": round(
                percentile(sorted(samples), 0.90),
                2,
            ),
        })

    supplied_ids = set(normalized_availability.keys())

    assigned_ids = {
        task.assigned_to
        for task in tasks
        if getattr(task, "assigned_to", None) is not None
    }

    missing_availability_ids = sorted(
        assigned_ids - supplied_ids
    )

    return {
        "status": "success",
        "iterations": simulations,
        "simulations": simulations,
        "active_tasks": len(tasks),
        "additional_tasks": additional_tasks,
        "total_simulated_tasks": (
            len(tasks) + additional_tasks
        ),
        "average_task_days": average_task_days,
        "duration_variation_percent": variation,
        "deadline_days": deadline_days,
        "seed": seed,

        "summary": {
            "mean_days": round(mean_days, 2),
            "median_days": round(median_days, 2),
            "p80_days": round(p80_days, 2),
            "p90_days": round(p90_days, 2),
            "p95_days": round(p95_days, 2),
            "on_time_probability": round(
                on_time_probability,
                4,
            ),
            "delay_probability": round(
                1 - on_time_probability,
                4,
            ),
        },

        "simulated_total_days": {
            "mean": round(mean_days, 2),
            "median": round(median_days, 2),
            "p80": round(p80_days, 2),
            "p90": round(p90_days, 2),
            "p95": round(p95_days, 2),
        },

        "distribution": distribution,

        "investigator_completion": investigator_results,

        "availability_data": {
            "provided_investigator_count": len(supplied_ids),
            "missing_availability_investigator_ids": (
                missing_availability_ids
            ),
            "missing_values_assumed_probability": 1.0,
        },

        "risk_assessment": {
            "level": risk_level,
            "on_time_probability": round(
                on_time_probability,
                4,
            ),
            "delay_probability": round(
                1 - on_time_probability,
                4,
            ),
        },

        "assumptions": [
            "Task durations use stored min/estimated/max values when available.",
            "Tasks without stored ranges use the supplied average and variation.",
            "Tasks assigned to the same investigator are simulated sequentially.",
            "Different investigator queues are simulated in parallel.",
            "Unassigned tasks are simulated in a separate unassigned queue.",
            "Missing availability values use an explicit 100% availability assumption.",
            "Simulation estimates are not guaranteed completion dates.",
        ],

        "notice": (
            "Monte Carlo results are estimates based on supplied task "
            "ranges, availability assumptions and random sampling."
        ),
    }


# ============================================================
# MODULE 7: MULTI-CRITERIA DECISION ANALYSIS - AHP
# ============================================================

def calculate_ahp_weights(matrix):
    """
    AHP priority weights using normalized column averages.
    """

    if (
        not isinstance(matrix, (list, tuple))
        or not matrix
    ):
        raise ValueError(
            "AHP matrix must be a non-empty square matrix."
        )

    size = len(matrix)

    if size > 10:
        raise ValueError(
            "AHP supports a maximum of 10 criteria."
        )

    if any(
        not isinstance(row, (list, tuple))
        or len(row) != size
        for row in matrix
    ):
        raise ValueError(
            "AHP matrix must be square."
        )

    values = [
        [
            _number(value, None)
            for value in row
        ]
        for row in matrix
    ]

    if any(
        value is None or value <= 0
        for row in values
        for value in row
    ):
        raise ValueError(
            "All AHP comparison values must be positive finite numbers."
        )

    for i in range(size):

        if abs(values[i][i] - 1.0) > 1e-6:
            raise ValueError(
                "AHP diagonal values must all equal 1."
            )

        for j in range(size):

            reciprocal = 1.0 / values[i][j]

            if abs(
                values[j][i] - reciprocal
            ) > 0.02:

                raise ValueError(
                    "AHP matrix must be reciprocal. "
                    "For each pair, a[i][j] must equal 1/a[j][i]."
                )

    column_sums = [
        sum(
            values[row][col]
            for row in range(size)
        )
        for col in range(size)
    ]

    if any(
        total <= 0 or not isfinite(total)
        for total in column_sums
    ):
        raise ValueError(
            "AHP matrix column sums must be positive and finite."
        )

    normalized = [
        [
            values[row][col] / column_sums[col]
            for col in range(size)
        ]
        for row in range(size)
    ]

    weights = [
        sum(row) / size
        for row in normalized
    ]

    weight_total = sum(weights)

    if (
        weight_total <= 0
        or not isfinite(weight_total)
    ):
        raise ValueError(
            "Unable to calculate AHP priority weights."
        )

    weights = [
        weight / weight_total
        for weight in weights
    ]

    weighted_sum = [
        sum(
            values[i][j] * weights[j]
            for j in range(size)
        )
        for i in range(size)
    ]

    lambda_values = [
        weighted_sum[i] / weights[i]
        for i in range(size)
        if weights[i] > 0
    ]

    lambda_max = (
        sum(lambda_values) / len(lambda_values)
        if lambda_values
        else float(size)
    )

    consistency_index = (
        max(
            0.0,
            (lambda_max - size) / (size - 1),
        )
        if size > 1
        else 0.0
    )

    random_index_table = {
        1: 0.00,
        2: 0.00,
        3: 0.58,
        4: 0.90,
        5: 1.12,
        6: 1.24,
        7: 1.32,
        8: 1.41,
        9: 1.45,
        10: 1.49,
    }

    random_index = random_index_table.get(
        size,
        1.49,
    )

    consistency_ratio = (
        consistency_index / random_index
        if random_index > 0
        else 0.0
    )

    return {
        "weights": [
            round(weight, 6)
            for weight in weights
        ],

        "lambda_max": round(lambda_max, 6),

        "consistency_index": round(
            consistency_index,
            6,
        ),

        "random_index": round(
            random_index,
            6,
        ),

        "consistency_ratio": round(
            consistency_ratio,
            6,
        ),

        "consistency_acceptable": (
            consistency_ratio <= 0.10
        ),

        "method": (
            "Normalized column average priority vector"
        ),
    }


# ============================================================
# MODULE 7: MULTI-CRITERIA DECISION ANALYSIS - TOPSIS
# ============================================================

def calculate_topsis(
    decision_matrix,
    weights,
    criteria_types,
):
    """
    TOPSIS using a numeric decision matrix.
    """

    if (
        not isinstance(decision_matrix, (list, tuple))
        or not decision_matrix
    ):
        raise ValueError(
            "TOPSIS requires at least one alternative."
        )

    if (
        not isinstance(weights, (list, tuple))
        or not weights
    ):
        raise ValueError(
            "TOPSIS requires criterion weights."
        )

    criteria_count = len(weights)

    if (
        not isinstance(criteria_types, (list, tuple))
        or len(criteria_types) != criteria_count
    ):
        raise ValueError(
            "Criteria types count must match the number of weights."
        )

    matrix = []

    for row in decision_matrix:

        if not isinstance(row, (list, tuple)):
            raise ValueError(
                "Each decision matrix row must be a list."
            )

        if len(row) != criteria_count:
            raise ValueError(
                "Each alternative must have one value per criterion."
            )

        converted = []

        for value in row:

            number = _number(value, None)

            if number is None:
                raise ValueError(
                    "TOPSIS decision matrix values must be numeric and finite."
                )

            converted.append(number)

        matrix.append(converted)

    numeric_weights = [
        _number(weight, None)
        for weight in weights
    ]

    if any(
        weight is None or weight < 0
        for weight in numeric_weights
    ):
        raise ValueError(
            "TOPSIS weights must be non-negative finite numbers."
        )

    total_weight = sum(numeric_weights)

    if (
        total_weight <= 0
        or not isfinite(total_weight)
    ):
        raise ValueError(
            "At least one TOPSIS weight must be positive."
        )

    normalized_weights = [
        weight / total_weight
        for weight in numeric_weights
    ]

    normalized_types = [
        str(value).lower().strip()
        for value in criteria_types
    ]

    if any(
        value not in {"benefit", "cost"}
        for value in normalized_types
    ):
        raise ValueError(
            "Criteria types must be 'benefit' or 'cost'."
        )

    row_count = len(matrix)

    denominators = []

    for col in range(criteria_count):

        denominator = hypot(
            *[
                matrix[row][col]
                for row in range(row_count)
            ]
        )

        denominators.append(denominator)

    normalized_matrix = []

    for row in range(row_count):

        normalized_row = []

        for col in range(criteria_count):

            denominator = denominators[col]

            normalized_value = (
                matrix[row][col] / denominator
                if denominator > 0
                else 0.0
            )

            normalized_row.append(
                normalized_value * normalized_weights[col]
            )

        normalized_matrix.append(normalized_row)

    ideal_best = []
    ideal_worst = []

    for col in range(criteria_count):

        column_values = [
            normalized_matrix[row][col]
            for row in range(row_count)
        ]

        if normalized_types[col] == "benefit":

            ideal_best.append(max(column_values))
            ideal_worst.append(min(column_values))

        else:

            ideal_best.append(min(column_values))
            ideal_worst.append(max(column_values))

    rankings = []

    for row_index, row in enumerate(normalized_matrix):

        distance_best = hypot(
            *[
                row[col] - ideal_best[col]
                for col in range(criteria_count)
            ]
        )

        distance_worst = hypot(
            *[
                row[col] - ideal_worst[col]
                for col in range(criteria_count)
            ]
        )

        denominator = distance_best + distance_worst

        closeness = (
            distance_worst / denominator
            if denominator > 0
            else 0.0
        )

        rankings.append({
            "alternative_index": row_index,
            "rank": None,

            "closeness_coefficient": round(
                closeness,
                6,
            ),

            "score": round(
                closeness,
                6,
            ),

            "distance_to_ideal_best": round(
                distance_best,
                6,
            ),

            "distance_to_ideal_worst": round(
                distance_worst,
                6,
            ),
        })

    rankings.sort(
        key=lambda item: item["closeness_coefficient"],
        reverse=True,
    )

    for rank, item in enumerate(rankings, start=1):
        item["rank"] = rank

    return rankings


# ============================================================
# SHARED LAB OVERVIEW
# ============================================================

def get_lab_overview(db: Session, user):

    firs = get_scoped_firs(db, user)
    tasks = get_scoped_tasks(db, user)
    links = get_scoped_case_links(db, user)
    events = get_scoped_events(db, user)

    role = _value(getattr(user, "role", None))

    return {
        "scope": get_user_scope(user)["type"],

        "total_firs": len(firs),
        "total_tasks": len(tasks),
        "total_case_links": len(links),
        "total_investigation_events": len(events),

        "permissions": {
            "can_run_analysis": role in {
                "ADMIN",
                "STATION_OFFICER",
                "CHIEF_OFFICER",
                "INVESTIGATOR",
            },

            "can_change_criteria": (
                _is_station_officer(user)
                or role == "INVESTIGATOR"
            ),

            "can_save_results": _is_chief_officer(user),
        },

        "modules": [
            "explainable_intelligence",
            "sequential_pattern_analysis",
            "resource_optimization",
            "investigation_process_mining",
            "monte_carlo_simulation",
        ],
    }
