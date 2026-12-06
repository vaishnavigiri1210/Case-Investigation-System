from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.models import task
from backend.app.models.task import Task
from backend.app.models.fir import FIR
from backend.app.models.user import User
from backend.app.models.case_link import CaseLink
from backend.app.models.evidence import Evidence


def _role(user):
    value = getattr(user, "role", "")
    return str(getattr(value, "value", value)).upper()


def _enum(value):
    return str(getattr(value, "value", value) or "").upper()


def _priority(fir):
    value = _enum(getattr(fir, "priority", None))

    return {
        "CRITICAL": "URGENT",
        "HIGH": "HIGH",
        "MEDIUM": "MEDIUM",
        "LOW": "LOW",
    }.get(value, "MEDIUM")


def _duration(category):
    """
    Initial planning estimates, not measured historical durations.
    They can later be replaced with validated project data.
    """
    estimates = {
        "INITIAL_REVIEW": (1.0, 2.0, 3.0),
        "SUSPECT_VERIFICATION": (1.0, 3.0, 5.0),
        "WITNESS_STATEMENT": (1.0, 2.0, 4.0),
        "VEHICLE_VERIFICATION": (1.0, 2.0, 4.0),
        "EVIDENCE_REVIEW": (1.0, 3.0, 6.0),
        "CCTV_REVIEW": (1.0, 2.0, 4.0),
        "LOCATION_VERIFICATION": (1.0, 2.0, 4.0),
        "CROSS_STATION_COORDINATION": (1.0, 3.0, 5.0),
        "CASE_DOCUMENTATION": (1.0, 2.0, 3.0),
        "CANDIDATE_LINK_VERIFICATION": (1.0, 2.0, 4.0),
    }

    return estimates.get(category, (1.0, 2.0, 4.0))

TASK_CATEGORY_SKILLS = {
    "INITIAL_REVIEW": "EVIDENCE_ANALYSIS",
    "SUSPECT_VERIFICATION": "SUSPECT_IDENTIFICATION",
    "WITNESS_STATEMENT": "WITNESS_INTERVIEW",
    "VEHICLE_VERIFICATION": "VEHICLE_INVESTIGATION",
    "EVIDENCE_REVIEW": "EVIDENCE_ANALYSIS",
    "CCTV_REVIEW": "CCTV_ANALYSIS",
    "LOCATION_VERIFICATION": "FIELD_INVESTIGATION",
    "CANDIDATE_LINK_VERIFICATION": "EVIDENCE_ANALYSIS",
    "CROSS_STATION_COORDINATION": "FIELD_INVESTIGATION",
    "CASE_DOCUMENTATION": "DOCUMENT_FORENSICS",
}

def _task_definition(fir, category, title, description, case_link=None):
    minimum, estimated, maximum = _duration(category)

    return {
        "task_title": title,
        "task_description": description,
        "task_category": category,
        "related_fir_id": fir.id,
        "related_case_link_id": (
            case_link.id if case_link is not None else None
        ),
        "required_skill": TASK_CATEGORY_SKILLS.get(category),
        "assigned_station_id": fir.station_id,
        "priority": _priority(fir),
        "estimated_duration_days": estimated,
        "min_duration_days": minimum,
        "max_duration_days": maximum,
    }


def _build_suggestions(db: Session, fir: FIR):
    suggestions = []

    status = _enum(fir.status)

    if status in {"REGISTERED", "PENDING"}:
        suggestions.append(_task_definition(
            fir,
            "INITIAL_REVIEW",
            "Initial case review",
            "Review the available FIR information and identify any "
            "investigation requirements. This is a suggested task.",
        ))

    person_links = getattr(fir, "fir_persons", []) or []

    suspects = [
        item for item in person_links
        if _enum(getattr(item, "person_role", None)) == "SUSPECT"
    ]

    witnesses = [
        item for item in person_links
        if _enum(getattr(item, "person_role", None)) == "WITNESS"
    ]

    if suspects:
        suggestions.append(_task_definition(
            fir,
            "SUSPECT_VERIFICATION",
            "Verify suspect information",
            "Review and verify the recorded suspect-related information. "
            "Recorded allegations are not established facts.",
        ))

    if witnesses:
        suggestions.append(_task_definition(
            fir,
            "WITNESS_STATEMENT",
            "Review witness statement requirements",
            "Review the available witness information and determine "
            "whether a statement is required.",
        ))

    vehicle_links = getattr(fir, "fir_vehicles", []) or []

    if vehicle_links:
        suggestions.append(_task_definition(
            fir,
            "VEHICLE_VERIFICATION",
            "Verify vehicle references",
            "Review vehicle references associated with this FIR.",
        ))

    evidence_records = (
        db.query(Evidence)
        .filter(Evidence.fir_id == fir.id)
        .all()
    )

    for evidence in evidence_records:
        link_status = _enum(evidence.link_status)

        if link_status in {"UNLINKED", "SUGGESTED"}:
            title = (
                evidence.evidence_title or "Evidence record"
            )

            suggestions.append(_task_definition(
                fir,
                "EVIDENCE_REVIEW",
                "Review evidence reference",
                f"Review evidence record: {title}. "
                "Its current link status requires attention.",
            ))

        evidence_text = " ".join([
            str(evidence.evidence_title or ""),
            str(evidence.description or ""),
            str(evidence.original_filename or ""),
        ]).lower()

        if (
            "cctv" in evidence_text
            and link_status in {"UNLINKED", "SUGGESTED"}
        ):
            suggestions.append(_task_definition(
                fir,
                "CCTV_REVIEW",
                "Review CCTV reference",
                "A CCTV reference is present in the evidence metadata. "
                "Review availability and relevance.",
            ))

    if fir.incident_location:
        suggestions.append(_task_definition(
            fir,
            "LOCATION_VERIFICATION",
            "Verify incident location",
            "Review the recorded incident location and verify "
            "the available location details.",
        ))

    links = (
        db.query(CaseLink)
        .filter(
            (
                (CaseLink.fir_id_1 == fir.id)
                | (CaseLink.fir_id_2 == fir.id)
            ),
            CaseLink.review_status.in_([
                "PENDING",
                "NEEDS_MORE_INFORMATION",
            ]),
        )
        .all()
    )

    for link in links:
        other_fir_id = (
            link.fir_id_2
            if link.fir_id_1 == fir.id
            else link.fir_id_1
        )

        other_fir = db.query(FIR).filter(
            FIR.id == other_fir_id
        ).first()

        suggestions.append(_task_definition(
            fir,
            "CANDIDATE_LINK_VERIFICATION",
            "Verify candidate case link",
            f"Review candidate link #{link.id}. "
            "The mathematical/ML result is only a lead and requires "
            "human verification.",
            case_link=link,
        ))

        if (
            other_fir is not None
            and other_fir.station_id != fir.station_id
        ):
            suggestions.append(_task_definition(
                fir,
                "CROSS_STATION_COORDINATION",
                "Coordinate cross-station case review",
                f"Coordinate review of candidate link #{link.id} "
                "with the other station. No link is treated as proven.",
                case_link=link,
            ))

    if not fir.description or len(fir.description.strip()) < 20:
        suggestions.append(_task_definition(
            fir,
            "CASE_DOCUMENTATION",
            "Review case documentation",
            "Review whether the available case description and "
            "documentation need completion.",
        ))

    return suggestions


def generate_fir_task_suggestions(
    db: Session,
    fir_id: int,
    current_user: User,
):
    role = _role(current_user)

    if role not in {"ADMIN", "STATION_OFFICER", "CHIEF_OFFICER"}:
        raise HTTPException(
            status_code=403,
            detail="Only Admin or Station Officer can generate task suggestions.",
        )

    fir = db.query(FIR).filter(FIR.id == fir_id).first()

    if fir is None:
        raise HTTPException(status_code=404, detail="FIR not found.")

    if role != "ADMIN" and fir.station_id != current_user.station_id:
        raise HTTPException(
            status_code=403,
            detail="FIR is outside your station scope.",
        )

    definitions = _build_suggestions(db, fir)

    created = []
    skipped = 0

    for item in definitions:
        generation_key = (
            f"FIR:{fir.id}:{item['task_category']}:"
            f"{item.get('related_case_link_id') or 0}"
        )

        existing = db.query(Task).filter(
            Task.generation_key == generation_key
        ).first()

        if existing is not None:
            skipped += 1
            continue

        task = Task(
            **item,
            generation_source="AUTO",
            generation_key=generation_key,
            generation_status="PENDING_REVIEW",
            status="CREATED",
            assigned_to=None,
            created_by=current_user.id,
        )

        db.add(task)
        created.append(task)

    db.commit()

    for task in created:
        db.refresh(task)

    return {
        "fir_id": fir.id,
        "generated_count": len(created),
        "skipped_existing_count": skipped,
        "tasks": created,
    }


def review_generated_task(
    db: Session,
    task_id: int,
    decision: str,
    remarks: str | None,
    current_user: User,
):
    role = _role(current_user)

    if role not in {"ADMIN", "STATION_OFFICER", "CHIEF_OFFICER"}:
        raise HTTPException(
            status_code=403,
            detail="Only authorized officers can review generated tasks.",
        )

    task = db.query(Task).filter(Task.id == task_id).first()

    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")

    if role != "ADMIN" and task.assigned_station_id != current_user.station_id:
        raise HTTPException(
            status_code=403,
            detail="Task is outside your station scope.",
        )

    if task.generation_source != "AUTO":
        raise HTTPException(
            status_code=400,
            detail="Only automatically generated suggestions can be reviewed here.",
        )

    if task.generation_status != "PENDING_REVIEW":
        raise HTTPException(
            status_code=409,
            detail="This generated task has already been reviewed.",
        )

    if decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Invalid review decision.")

    task.generation_status = decision

    if decision == "REJECTED":
        task.status = "CANCELLED"
        task.completion_remarks = remarks or "Suggestion rejected."

    elif remarks:
        task.task_description = (
            (task.task_description or "") + "\nOfficer review: " + remarks
        )

    db.commit()
    db.refresh(task)
    if decision == "APPROVED":

     if not task.required_skill:
        task.required_skill = TASK_CATEGORY_SKILLS.get(
            task.task_category,
            "EVIDENCE_ANALYSIS",
        )

    db.commit()
    db.refresh(task)

    try:
        from backend.app.services.investigator_allocation import (
            run_investigator_allocation,
        )

        task.auto_allocation = run_investigator_allocation(
            db=db,
            optimizer_user=current_user,
        )

        db.refresh(task)

    except Exception as exc:
        db.rollback()
        db.refresh(task)

        task.auto_allocation = {
            "success": False,
            "message": "Task was approved, but automatic allocation failed.",
            "error": str(exc),
        }

    return task
