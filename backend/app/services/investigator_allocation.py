"""Automatic investigator task allocation.

Rules:
- Same police station only.
- Exact required-skill match only.
- Active investigator and active resource profile required.
- Availability must be greater than zero.
- max_active_tasks is a soft workload target, not a hard limit.
- Existing assignments are never changed.
- Assignment is persisted as assigned_to + status=ASSIGNED.
- No manual allocation approval is required.
"""

import json
import logging
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.app.models.user import User
from backend.app.models.task import Task
from backend.app.models.investigator_resource_profile import (
    InvestigatorResourceProfile,
)
from backend.app.models.allocation_run import AllocationRun
from backend.app.models.allocation_recommendation import (
    AllocationRecommendation,
)

logger = logging.getLogger(__name__)

ACTIVE_TASK_STATUSES = (
    "CREATED",
    "ASSIGNED",
    "IN_PROGRESS",
    "ON_HOLD",
)


def normalize(value):
    if value is None:
        return ""
    if hasattr(value, "value"):
        value = value.value
    return str(value).strip().upper()


def parse_skills(value):
    if value is None:
        return set()

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            value = value.split(",")

    if isinstance(value, dict):
        value = [
            key for key, enabled in value.items()
            if str(enabled).strip().lower()
            in {"1", "true", "yes"}
        ]

    if isinstance(value, str):
        value = [value]

    if not isinstance(value, (list, tuple, set)):
        return set()

    return {
        normalize(item)
        for item in value
        if normalize(item)
    }


def get_role(user):
    role = normalize(getattr(user, "role", None))

    if (
        role == "STATION_OFFICER"
        and bool(getattr(user, "is_chief_officer", False))
    ):
        return "CHIEF_OFFICER"

    return role


def priority_score(task):
    return {
        "URGENT": 100,
        "HIGH": 80,
        "MEDIUM": 55,
        "LOW": 30,
    }.get(normalize(task.priority), 30)


def deadline_score(task, now):
    due = task.due_date

    if due is None:
        return 0

    if due.tzinfo is not None:
        compare_now = datetime.now(due.tzinfo)
    else:
        compare_now = now.replace(tzinfo=None)

    days = (due - compare_now).total_seconds() / 86400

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


def workload_score(person, current_workload):
    # A zero capacity value is treated as a soft target of one.
    # It does NOT make an otherwise qualified investigator ineligible.
    target = max(1, int(person["max_active_tasks"] or 0))
    return current_workload / target


def get_unallocated_reason(task, station_users):
    station_id = task.assigned_station_id
    required_skill = normalize(task.required_skill)

    if not station_id:
        return (
            "MISSING_STATION",
            "Task has no assigned police station.",
        )

    if not required_skill:
        return (
            "MISSING_REQUIRED_SKILL",
            "Task has no required skill. Set a valid required skill before allocation.",
        )

    if not station_users:
        return (
            "NO_ACTIVE_INVESTIGATOR",
            "No active investigator exists at this task's station.",
        )

    with_profile = [
        person for person in station_users
        if person["profile_active"]
    ]

    if not with_profile:
        return (
            "NO_ACTIVE_RESOURCE_PROFILE",
            "No active investigator resource profile exists at this station.",
        )

    skill_match = [
        person for person in with_profile
        if required_skill in person["skills"]
    ]

    if not skill_match:
        return (
            "NO_SKILL_MATCH",
            f"No active investigator at this station has the exact skill: {required_skill}.",
        )

    available = [
        person for person in skill_match
        if person["availability_probability"] > 0
    ]

    if not available:
        return (
            "NO_AVAILABLE_INVESTIGATOR",
            "Matching investigators are currently marked unavailable.",
        )

    return (
        "ALLOCATION_NOT_COMPLETED",
        "A qualified investigator exists, but the database assignment did not complete. Check backend logs and retry.",
    )


def compatibility_score(task, person, projected_workload, now):
    target = max(1, int(person["max_active_tasks"] or 0))
    utilization = projected_workload / target

    workload_component = max(
        0.0,
        100.0 - min(150.0, utilization * 50.0),
    )

    score = (
        0.50 * priority_score(task)
        + 0.20 * deadline_score(task, now)
        + 0.20 * workload_component
        + 0.10 * person["availability_probability"] * 100.0
    )

    return round(max(0.0, min(100.0, score)), 2)


def run_investigator_allocation(
    db: Session,
    optimizer_user,
    priority_weight=60,
    deadline_weight=40,
    strategy="BALANCED",
    task_ids=None,
):
    """Assign all eligible unassigned CREATED tasks and commit."""

    role = get_role(optimizer_user)

    if role not in {"ADMIN", "STATION_OFFICER", "CHIEF_OFFICER"}:
        raise PermissionError(
            "Only Admin or Station/Chief Officer can run allocation."
        )

    if role != "ADMIN" and not optimizer_user.station_id:
        raise ValueError(
            "The officer account is not linked to a police station."
        )

    strategy = normalize(strategy or "BALANCED")

    if strategy not in {"BALANCED", "PRIORITY", "DEADLINE"}:
        strategy = "BALANCED"

    priority_weight = float(priority_weight)
    deadline_weight = float(deadline_weight)

    if (
        priority_weight < 0
        or deadline_weight < 0
        or priority_weight + deadline_weight <= 0
    ):
        raise ValueError(
            "At least one allocation weight must be greater than zero."
        )

    weight_total = priority_weight + deadline_weight
    priority_weight /= weight_total
    deadline_weight /= weight_total

    now = datetime.utcnow()

    try:
        # Lock profiles and investigator rows during this allocation run.
        profiles = (
            db.query(InvestigatorResourceProfile)
            .with_for_update()
            .all()
        )

        profile_map = {
            int(profile.user_id): profile
            for profile in profiles
        }

        user_query = (
            db.query(User)
            .filter(
                User.role == "INVESTIGATOR",
                User.is_active.is_(True),
            )
        )

        if role != "ADMIN":
            user_query = user_query.filter(
                User.station_id == optimizer_user.station_id
            )

        users = (
            user_query
            .order_by(User.id.asc())
            .with_for_update()
            .all()
        )

        station_users = {}
        all_investigators = []

        for user in users:
            if not user.station_id:
                continue

            profile = profile_map.get(int(user.id))

            person = {
                "user_id": int(user.id),
                "name": user.full_name or f"Investigator #{user.id}",
                "station_id": int(user.station_id),
                "profile_active": bool(
                    profile and profile.is_active
                ),
                "skills": (
                    parse_skills(profile.skills)
                    if profile and profile.is_active
                    else set()
                ),
                "max_active_tasks": (
                    int(profile.max_active_tasks or 0)
                    if profile else 0
                ),
                "availability_probability": (
                    max(
                        0.0,
                        min(
                            1.0,
                            float(profile.availability_probability or 0),
                        ),
                    )
                    if profile and profile.is_active
                    else 0.0
                ),
            }

            all_investigators.append(person)
            station_users.setdefault(
                person["station_id"], []
            ).append(person)

        # Count existing active assignments. Unassigned tasks are not counted.
        workload_rows = (
            db.query(Task.assigned_to, func.count(Task.id))
            .filter(
                Task.assigned_to.isnot(None),
                Task.status.in_(ACTIVE_TASK_STATUSES),
            )
            .group_by(Task.assigned_to)
            .all()
        )

        workload = {
            int(user_id): int(count)
            for user_id, count in workload_rows
            if user_id is not None
        }

        # Include CREATED tasks that are not rejected.
        # PENDING_REVIEW generated tasks can also be auto-assigned
        # when they have a real required skill and a qualified investigator.
        task_query = (
            db.query(Task)
            .filter(
                Task.assigned_to.is_(None),
                Task.status == "CREATED",
                or_(
                    Task.generation_status.is_(None),
                    Task.generation_status != "REJECTED",
                ),
            )
        )

        # A task created from the task form is allocated on its own.
        # Batch optimizer calls omit task_ids and retain batch behavior.
        if task_ids:
            task_query = task_query.filter(Task.id.in_(task_ids))

        if role != "ADMIN":
            task_query = task_query.filter(
                Task.assigned_station_id == optimizer_user.station_id
            )

        tasks = (
            task_query
            .order_by(Task.id.asc())
            .with_for_update()
            .all()
        )

        candidate_map = {}

        for task in tasks:
            task_station = (
                int(task.assigned_station_id)
                if task.assigned_station_id is not None
                else None
            )
            required_skill = normalize(task.required_skill)

            candidates = [person
                          for person in station_users.get(task_station, [])
                          if (
        person["station_id"] == int(task.assigned_station_id)
        and required_skill
        and required_skill in person["skills"]
        and person["availability_probability"] > 0
    )
]

            candidate_map[task.id] = candidates

        def task_rank(task):
            p_score = priority_score(task)
            d_score = deadline_score(task, now)

            if strategy == "PRIORITY":
                return p_score

            if strategy == "DEADLINE":
                return d_score

            return (
                priority_weight * p_score
                + deadline_weight * d_score
            )

        # Allocate scarce-skill tasks first, then higher priority/deadline.
        tasks.sort(
            key=lambda task: (
                len(candidate_map.get(task.id, []))
                if candidate_map.get(task.id)
                else 10**9,
                -task_rank(task),
                task.id,
            )
        )

        run = AllocationRun(
            station_id=(
                optimizer_user.station_id
                if role != "ADMIN"
                else None
            ),
            created_by=optimizer_user.id,
            strategy="AUTO_BALANCED_SKILL_MATCHING",
            run_status="COMPLETED",
            configuration={
                "same_station_required": True,
                "exact_skill_required": True,
                "active_profile_required": True,
                "availability_required": True,
                "capacity_policy": "SOFT_TARGET_ALLOW_OVERFLOW",
                "priority_weight": priority_weight,
                "deadline_weight": deadline_weight,
                "strategy": strategy,
            },
            total_tasks=len(tasks),
            recommended_tasks=0,
            unallocated_tasks=0,
        )

        db.add(run)
        db.flush()

        assignments = []
        assigned_task_ids = set()
        over_capacity_count = 0

        for task in tasks:
            candidates = candidate_map.get(task.id, [])

            if not candidates:
                continue

            # Lowest relative workload wins.
            # If all are at/over target, the least-loaded qualified
            # investigator is still selected.
            candidates.sort(
                key=lambda person: (
                    workload_score(
                        person,
                        workload.get(person["user_id"], 0),
                    ),
                    workload.get(person["user_id"], 0),
                    -person["availability_probability"],
                    person["user_id"],
                )
            )

            selected = candidates[0]
            investigator_id = selected["user_id"]

            projected_workload = (
                workload.get(investigator_id, 0) + 1
            )

            capacity_target = max(
                1,
                selected["max_active_tasks"],
            )

            over_capacity = projected_workload > capacity_target

            # Persist the real task assignment.
            task.assigned_to = investigator_id
            task.status = "ASSIGNED"

            # A generated task is treated as accepted when assigned.
            if normalize(task.generation_status) == "PENDING_REVIEW":
                task.generation_status = "APPROVED"

            db.flush()

            score = compatibility_score(
                task,
                selected,
                projected_workload,
                now,
            )

            recommendation = AllocationRecommendation(
                allocation_run_id=run.id,
                task_id=task.id,
                recommended_investigator_id=investigator_id,
                compatibility_score=Decimal(str(score)),
                recommendation_reason=(
                    "Automatically assigned after exact skill, "
                    "same-station, active profile and availability "
                    "validation with workload balancing."
                ),
                decision_status="APPROVED",
                decided_by=optimizer_user.id,
                decided_at=now,
                decision_remarks=(
                    "AUTO_ASSIGNED. No manual allocation approval required."
                    + (
                        " Workload target exceeded because this was "
                        "the least-loaded qualified available investigator."
                        if over_capacity else ""
                    )
                ),
            )

            db.add(recommendation)

            workload[investigator_id] = projected_workload
            assigned_task_ids.add(task.id)

            if over_capacity:
                over_capacity_count += 1

            assignments.append({
                "task_id": task.id,
                "task_title": task.task_title,
                "station_id": task.assigned_station_id,
                "required_skill": normalize(task.required_skill),
                "investigator_id": investigator_id,
                "investigator_name": selected["name"],
                "assigned_to": investigator_id,
                "status": "ASSIGNED",
                "compatibility_score": score,
                "workload_after_assignment": projected_workload,
                "capacity_target": capacity_target,
                "over_capacity": over_capacity,
                "decision_status": "APPROVED",
            })

        unallocated_details = []

        for task in tasks:
            if task.id in assigned_task_ids:
                continue

            station_id = (
                int(task.assigned_station_id)
                if task.assigned_station_id is not None
                else None
            )

            reason_code, reason = get_unallocated_reason(
                task,
                station_users.get(station_id, []),
            )

            unallocated_details.append({
                "task_id": task.id,
                "task_title": task.task_title,
                "station_id": task.assigned_station_id,
                "required_skill": normalize(task.required_skill),
                "reason_code": reason_code,
                "reason": reason,
            })

        reason_summary = {}

        for item in unallocated_details:
            code = item["reason_code"]
            reason_summary[code] = reason_summary.get(code, 0) + 1

        summary = {
            "allocation_run_id": run.id,
            "total_eligible_tasks": len(tasks),
            "assigned_tasks": len(assignments),
            "unallocated_tasks": len(unallocated_details),
            "over_capacity_assignments": over_capacity_count,
            "unallocated_reason_summary": reason_summary,
            "workload_after_allocation": {
                str(user_id): count
                for user_id, count in workload.items()
            },
        }

        run.recommended_tasks = len(assignments)
        run.unallocated_tasks = len(unallocated_details)
        run.result_summary = summary

        # This commit makes assigned_to and ASSIGNED durable in MySQL.
        db.commit()

        logger.info(
            "Allocation run %s completed: %s assigned, %s unallocated.",
            run.id,
            len(assignments),
            len(unallocated_details),
        )

        return {
            "success": True,
            "message": "Automatic investigator allocation completed.",
            **summary,
            "assignments": assignments,
            "recommendations": assignments,
            "unallocated_details": unallocated_details,
            "skipped_tasks": unallocated_details,
        }

    except Exception:
        db.rollback()
        logger.exception("Automatic investigator allocation failed.")
        raise
