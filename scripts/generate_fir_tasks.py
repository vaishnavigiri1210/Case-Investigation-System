
from datetime import datetime, timedelta
from collections import defaultdict

from backend.app.database import get_db
from backend.app.models.fir import FIR
from backend.app.models.task import Task
from backend.app.models.user import User


TARGET_TASKS = 200
GENERATION_PREFIX = "FIR-ACTION-V1:"

ACTIVE_FIR_STATUSES = {
    "REGISTERED",
    "UNDER_INVESTIGATION",
    "PENDING",
}

# Crime-specific investigation actions.
TASK_RULES = {
    "ROBBERY": [
        ("Reconstruct the robbery sequence", "FIELD_INVESTIGATION",
         "Prepare a chronological account of the reported incident. Verify the location, sequence of events and available witness accounts."),
        ("Verify witness accounts and movements", "WITNESS_INTERVIEW",
         "Identify available witnesses, record their statements and compare reported movements with the incident timeline."),
        ("Examine the reported scene and evidence", "CRIME_SCENE_EXAMINATION",
         "Review the recorded scene details and identify physical evidence requiring examination and documentation."),
    ],
    "SNATCHING": [
        ("Trace the reported escape route", "FIELD_INVESTIGATION",
         "Verify the reported incident location and examine possible escape routes using available case information."),
        ("Review nearby surveillance coverage", "CCTV_ANALYSIS",
         "Identify available CCTV sources near the incident location and document relevant footage for authorized review."),
        ("Verify victim and witness descriptions", "WITNESS_INTERVIEW",
         "Record and cross-check available descriptions of the incident, persons involved and direction of movement."),
    ],
    "THEFT": [
        ("Verify ownership and missing property details", "FIELD_INVESTIGATION",
         "Verify the complainant's description, ownership details and circumstances in which the property was reported missing."),
        ("Examine available evidence and leads", "EVIDENCE_ANALYSIS",
         "Review recorded evidence and identify outstanding verification steps relevant to the reported property loss."),
        ("Check location-based investigative leads", "FIELD_INVESTIGATION",
         "Review the incident location and document relevant leads requiring field verification."),
    ],
    "BURGLARY": [
        ("Inspect the reported entry and exit points", "CRIME_SCENE_EXAMINATION",
         "Review documented entry and exit points and identify physical evidence requiring examination."),
        ("Verify the property access timeline", "WITNESS_INTERVIEW",
         "Establish the available timeline of access to the premises using complainant and witness accounts."),
        ("Review nearby camera footage", "CCTV_ANALYSIS",
         "Identify available surveillance sources around the premises and document footage requiring authorized examination."),
    ],
    "CYBER_FRAUD": [
        ("Trace the reported digital transaction", "CYBER_INVESTIGATION",
         "Review available transaction references and prepare a trace of the reported digital payment for authorized follow-up."),
        ("Preserve and examine digital records", "DIGITAL_FORENSICS",
         "Identify relevant digital records and document preservation and examination requirements."),
        ("Verify the reported financial trail", "FINANCIAL_INVESTIGATION",
         "Organize available transaction details and identify financial records requiring verification through authorized channels."),
    ],
    "FORGERY": [
        ("Verify the disputed document details", "DOCUMENT_FORENSICS",
         "Identify the disputed document, record its available particulars and prepare it for appropriate forensic examination."),
        ("Establish the document submission trail", "FIELD_INVESTIGATION",
         "Verify where and when the document was submitted using the information recorded in the FIR."),
        ("Review supporting documentary evidence", "EVIDENCE_ANALYSIS",
         "Compare available supporting records and document inconsistencies requiring further verification."),
    ],
    "VEHICLE_THEFT": [
        ("Verify the missing vehicle particulars", "VEHICLE_INVESTIGATION",
         "Verify the recorded vehicle description, registration particulars and ownership information."),
        ("Trace reported vehicle movements", "FIELD_INVESTIGATION",
         "Identify available leads concerning the vehicle's last reported location and movements."),
        ("Review vehicle-related surveillance leads", "CCTV_ANALYSIS",
         "Identify relevant surveillance sources and document footage requiring authorized review."),
    ],
    "ASSAULT": [
        ("Record and verify incident witness accounts", "WITNESS_INTERVIEW",
         "Identify available witnesses and document their accounts of the reported incident."),
        ("Review medical and physical evidence", "MEDICAL_EVIDENCE",
         "Identify medical records and physical evidence referenced in the case that require authorized verification."),
        ("Examine the reported incident location", "CRIME_SCENE_EXAMINATION",
         "Review the recorded location and identify relevant physical evidence requiring documentation."),
    ],
}

PRIORITY_MAP = {
    "CRITICAL": ("URGENT", 95, 2, 1, 3),
    "HIGH": ("HIGH", 80, 4, 2, 6),
    "MEDIUM": ("MEDIUM", 60, 7, 3, 10),
    "LOW": ("LOW", 40, 14, 5, 20),
}


def enum_value(value):
    if value is None:
        return ""
    return str(getattr(value, "value", value)).strip().upper()


def main():
    db_generator = get_db()
    db = next(db_generator)

    try:
        # Require an active administrator as task creator.
        admin = (
            db.query(User)
            .filter(
                User.role == "ADMIN",
                User.is_active.is_(True),
            )
            .order_by(User.id.asc())
            .first()
        )

        if not admin:
            raise RuntimeError(
                "No active ADMIN account found. "
                "Activate an administrator before generating tasks."
            )

        existing_count = (
            db.query(Task)
            .filter(
                Task.generation_key.like(
                    GENERATION_PREFIX + "%"
                )
            )
            .count()
        )

        remaining = TARGET_TASKS - existing_count

        if remaining <= 0:
            print(
                f"Already have {existing_count} tasks "
                "from this generator. No duplicates created."
            )
            return

        # Only valid, active investigation FIRs are considered.
        firs = (
            db.query(FIR)
            .filter(
                FIR.status.in_(list(ACTIVE_FIR_STATUSES)),
                FIR.station_id.isnot(None),
            )
            .order_by(FIR.id.asc())
            .all()
        )

        candidates = []

        for fir in firs:
            crime = enum_value(
                getattr(fir, "incident_type", None)
            )

            if crime not in TASK_RULES:
                crime = enum_value(
                    getattr(fir, "crime_category", None)
                )

            if crime not in TASK_RULES:
                continue

            key = f"{GENERATION_PREFIX}{fir.id}"

            already_exists = (
                db.query(Task.id)
                .filter(Task.generation_key == key)
                .first()
            )

            if already_exists:
                continue

            candidates.append((fir, crime))

        if len(candidates) < remaining:
            raise RuntimeError(
                f"Need {remaining} more valid FIRs, "
                f"but only {len(candidates)} are available. "
                "No tasks were inserted."
            )

        now = datetime.now()
        created = 0
        skipped = defaultdict(int)

        for fir, crime in candidates[:remaining]:

            priority = enum_value(
                getattr(fir, "priority", None)
            )

            if priority not in PRIORITY_MAP:
                skipped["invalid_priority"] += 1
                continue

            task_priority, score, estimate, minimum, maximum = (
                PRIORITY_MAP[priority]
            )

            rules = TASK_RULES[crime]

            # Deterministic action selection across the FIR records.
            action_index = fir.id % len(rules)
            action_title, required_skill, description = (
                rules[action_index]
            )

            fir_number = (
                getattr(fir, "fir_number", None)
                or f"FIR record {fir.id}"
            )

            task_title = f"{action_title} — {fir_number}"

            task = Task(
                task_title=task_title,
                task_description=description,

                related_fir_id=fir.id,
                related_case_link_id=None,

                assigned_station_id=fir.station_id,
                assigned_to=None,

                created_by=admin.id,

                priority=task_priority,
                status="CREATED",

                due_date=now + timedelta(days=estimate),

                task_category=required_skill,
                required_skill=required_skill,

                generation_source="AUTO",
                generation_key=f"{GENERATION_PREFIX}{fir.id}",
                generation_status="PENDING_REVIEW",

                min_duration_days=minimum,
                estimated_duration_days=estimate,
                max_duration_days=maximum,

                priority_score=score,
            )

            db.add(task)
            created += 1

        db.commit()

        print("\nTASK GENERATION COMPLETED")
        print("-------------------------")
        print(f"New tasks inserted : {created}")
        print(f"Existing tasks     : {existing_count}")
        print(f"Total target       : {TARGET_TASKS}")
        print("Assignment         : Not assigned")
        print("Review status      : PENDING_REVIEW")
        print(f"Skipped records    : {dict(skipped)}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
