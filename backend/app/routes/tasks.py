from datetime import datetime
from pathlib import Path
from uuid import uuid4
import json

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, aliased

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user

from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.models.fir import FIR
from backend.app.models.case_link import CaseLink
from backend.app.models.task import Task
from backend.app.models.task_submission import (
    TaskSubmission,
    TaskAttachment,
)
from backend.app.models.investigator_resource_profile import (
    InvestigatorResourceProfile,
)

from backend.app.schemas.task import (
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskStatusUpdate,
    TaskListResponse,
    TaskOptionsResponse,
    TaskGenerationReview,
    TaskGenerationResponse,
)

from backend.app.services.task_service import (
    record_task_audit,
    create_task,
    get_task_by_id,
    get_tasks,
    update_task,
    update_task_status,
)
from backend.app.services.notification_service import create_notification
from backend.app.services.task_planning_service import (
    generate_fir_task_suggestions,
    review_generated_task,
)


router = APIRouter(
    prefix="/api/tasks",
    tags=["Task Coordination"],
)


# =========================================================
# FILE UPLOAD CONFIGURATION
# =========================================================

TASK_UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "uploads"
    / "task_documents"
)

MAX_TASK_FILE_SIZE = 10 * 1024 * 1024
MAX_TASK_FILES = 5

ALLOWED_TASK_FILES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document"
    ),
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


# =========================================================
# COMMON HELPERS
# =========================================================

def _task_role(user):
    role = getattr(user, "role", "")
    return str(getattr(role, "value", role)).upper().strip()


def _valid_task_file_signature(
    extension: str,
    content: bytes,
) -> bool:

    if extension == ".pdf":
        return content.startswith(b"%PDF-")

    if extension in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")

    if extension == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")

    if extension == ".doc":
        return content.startswith(
            bytes.fromhex("D0CF11E0A1B11AE1")
        )

    if extension == ".docx":
        return content.startswith(b"PK")

    return False


def _task_submission_payload(submission, attachments):

    return {
        "id": submission.id,
        "task_id": submission.task_id,
        "submitted_by": submission.submitted_by,
        "completion_remarks": submission.completion_remarks,
        "records_details": submission.records_details,
        "submitted_at": (
            submission.submitted_at.isoformat()
            if submission.submitted_at
            else None
        ),
        "attachments": [
            {
                "id": attachment.id,
                "original_filename": attachment.original_filename,
                "mime_type": attachment.mime_type,
                "file_size": attachment.file_size,
                "uploaded_at": (
                    attachment.uploaded_at.isoformat()
                    if attachment.uploaded_at
                    else None
                ),
                "download_url": (
                    f"/api/tasks/{submission.task_id}/attachments/"
                    f"{attachment.id}/download"
                ),
            }
            for attachment in attachments
        ],
    }


# =========================================================
# TASK OPTIONS
# =========================================================

@router.get(
    "/options",
    response_model=TaskOptionsResponse,
)
def get_task_options(
    station_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return stations, investigators, FIRs, case links and required skills.

    ADMIN:
        Can select any active station.

    STATION_OFFICER / CHIEF_OFFICER / INVESTIGATOR:
        Can access only their own active station.
    """

    role = _task_role(current_user)

    # -----------------------------------------------------
    # 1. RESOLVE STATION SCOPE
    # -----------------------------------------------------

    if role == "ADMIN":

        stations = (
            db.query(Station)
            .filter(Station.is_active.is_(True))
            .order_by(Station.station_name.asc())
            .all()
        )

        if station_id is None:
            selected_station_id = None

        else:
            selected_station = (
                db.query(Station)
                .filter(
                    Station.id == station_id,
                    Station.is_active.is_(True),
                )
                .first()
            )

            if selected_station is None:
                raise HTTPException(
                    status_code=404,
                    detail=(
                        "Selected station was not found "
                        "or is inactive."
                    ),
                )

            selected_station_id = selected_station.id

    else:

        if role not in {
            "STATION_OFFICER",
            "CHIEF_OFFICER",
            "INVESTIGATOR",
        }:
            raise HTTPException(
                status_code=403,
                detail="Your role cannot access task options.",
            )

        if current_user.station_id is None:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your account is not assigned "
                    "to a police station."
                ),
            )

        own_station = (
            db.query(Station)
            .filter(
                Station.id == current_user.station_id,
                Station.is_active.is_(True),
            )
            .first()
        )

        if own_station is None:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your assigned police station is "
                    "inactive or unavailable."
                ),
            )

        if (
            station_id is not None
            and station_id != own_station.id
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "You can access options only for "
                    "your assigned station."
                ),
            )

        stations = [own_station]
        selected_station_id = own_station.id

    station_options = [
        {
            "id": station.id,
            "station_code": station.station_code,
            "station_name": station.station_name,
            "district": station.district,
        }
        for station in stations
    ]

    # Admin must select a station before dependent options load.
    if selected_station_id is None:
        return {
            "stations": station_options,
            "investigators": [],
            "firs": [],
            "case_links": [],
            "required_skills": [],
            "selected_station_id": None,
        }

    # -----------------------------------------------------
    # 2. ACTIVE INVESTIGATORS OF SELECTED STATION
    # -----------------------------------------------------

    investigators = (
        db.query(User)
        .filter(
            User.station_id == selected_station_id,
            User.role == "INVESTIGATOR",
            User.is_active.is_(True),
        )
        .order_by(User.full_name.asc())
        .all()
    )

    investigator_options = [
        {
            "id": investigator.id,
            "full_name": investigator.full_name,
            "email": investigator.email,
            "badge_number": investigator.badge_number,
        }
        for investigator in investigators
    ]

    # -----------------------------------------------------
    # 3. AVAILABLE SKILLS FROM INVESTIGATOR PROFILES
    # -----------------------------------------------------

    profile_rows = (
    db.query(InvestigatorResourceProfile.skills)
    .join(
        User,
        User.id == InvestigatorResourceProfile.user_id,
    )
    .filter(
        User.station_id == selected_station_id,
        User.role == "INVESTIGATOR",
        User.is_active.is_(True),
        InvestigatorResourceProfile.is_active.is_(True),
    )
    .all()
)

    required_skills_set: set[str] = set()

    for (raw_skills,) in profile_rows:

        skills_value = raw_skills

        # Skills may be stored as JSON text.
        if isinstance(skills_value, str):

            try:
                skills_value = json.loads(skills_value)

            except (ValueError, TypeError):

                skills_value = [
                    item.strip()
                    for item in skills_value.split(",")
                    if item.strip()
                ]

        # Support dictionary format:
        # {"FIELD_INVESTIGATION": true}
        if isinstance(skills_value, dict):

            skills_value = [
                skill_name
                for skill_name, enabled in skills_value.items()
                if (
                    enabled is True
                    or str(enabled).strip().lower()
                    in {"1", "true", "yes"}
                )
            ]

        elif isinstance(skills_value, str):

            skills_value = [skills_value]

        elif not isinstance(
            skills_value,
            (list, tuple, set),
        ):

            skills_value = []

        for skill in skills_value:

            normalized_skill = str(skill).strip().upper()

            if normalized_skill:
                required_skills_set.add(normalized_skill)

    # Sort once after collecting all investigator skills.
    required_skills = sorted(required_skills_set)

    # -----------------------------------------------------
    # 4. FIR OPTIONS
    # -----------------------------------------------------

    fir_records = (
        db.query(FIR)
        .filter(
            FIR.station_id == selected_station_id
        )
        .order_by(FIR.created_at.desc())
        .limit(500)
        .all()
    )

    fir_options = [
        {
            "id": fir.id,
            "fir_number": fir.fir_number,
            "title": fir.title,
            "station_id": fir.station_id,
        }
        for fir in fir_records
    ]

    # -----------------------------------------------------
    # 5. CASE LINK OPTIONS
    # Show links where at least one FIR belongs
    # to the selected station.
    # -----------------------------------------------------

    fir_alias_1 = aliased(FIR)
    fir_alias_2 = aliased(FIR)

    case_link_records = (
        db.query(
            CaseLink,
            fir_alias_1.fir_number,
            fir_alias_2.fir_number,
        )
        .join(
            fir_alias_1,
            fir_alias_1.id == CaseLink.fir_id_1,
        )
        .join(
            fir_alias_2,
            fir_alias_2.id == CaseLink.fir_id_2,
        )
        .filter(
            (fir_alias_1.station_id == selected_station_id)
            | (fir_alias_2.station_id == selected_station_id)
        )
        .order_by(CaseLink.created_at.desc())
        .limit(500)
        .all()
    )

    case_link_options = []

    for link, fir_number_1, fir_number_2 in case_link_records:

        case_link_options.append(
            {
                "id": link.id,
                "fir_id_1": link.fir_id_1,
                "fir_id_2": link.fir_id_2,
                "review_status": link.review_status,
                "label": (
                    f"Link #{link.id} | "
                    f"{fir_number_1} ↔ {fir_number_2} | "
                    f"{link.review_status}"
                ),
            }
        )

    return {
        "stations": station_options,
        "investigators": investigator_options,
        "firs": fir_options,
        "case_links": case_link_options,
        "required_skills": required_skills,
        "selected_station_id": selected_station_id,
    }


# =========================================================
# CREATE TASK
# =========================================================
# =========================================================
# CREATE TASK — IMMEDIATE AUTOMATIC ASSIGNMENT
# =========================================================

@router.post("", status_code=201)
def create_new_task(
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Task service creates the task and invokes the allocator.
    task = create_task(
        db=db,
        task_data=task_data,
        current_user=current_user,
    )

    # Reload the actual database state after allocation.
    db.refresh(task)

    assigned_investigator = None

    if task.assigned_to is not None:
        investigator = (
            db.query(User)
            .filter(
                User.id == task.assigned_to,
                User.station_id == task.assigned_station_id,
                User.role == "INVESTIGATOR",
            )
            .first()
        )

        if investigator is not None:
            assigned_investigator = {
                "id": investigator.id,
                "full_name": investigator.full_name,
                "email": investigator.email,
            }

    allocation_result = getattr(
        task,
        "auto_allocation",
        None,
    )

    task_status = getattr(task.status, "value", task.status)

    is_assigned = (
        task.assigned_to is not None
        and str(task_status).upper() == "ASSIGNED"
        and assigned_investigator is not None
    )

    task_payload = {
        "id": task.id,
        "task_title": task.task_title,
        "task_description": task.task_description,
        "task_category": task.task_category,
        "assigned_station_id": task.assigned_station_id,
        "required_skill": task.required_skill,
        "assigned_to": task.assigned_to,
        "assigned_investigator": assigned_investigator,
        "created_by": task.created_by,
        "priority": getattr(task.priority, "value", task.priority),
        "status": task_status,
        "due_date": (
            task.due_date.isoformat()
            if task.due_date
            else None
        ),
        "created_at": (
            task.created_at.isoformat()
            if task.created_at
            else None
        ),
    }

    return {
        "success": True,
        "task_created": True,
        "automatically_assigned": is_assigned,
        "message": (
            "Task created and automatically assigned successfully."
            if is_assigned
            else
            "Task created, but no qualified available investigator "
            "was assigned. Check the allocation result."
        ),
        "id": task.id,
        "task_id": task.id,
        "assigned_to": task.assigned_to,
        "status": task_status,
        "task": task_payload,
        "assigned_investigator": assigned_investigator,
        "auto_allocation": allocation_result,
    }
# =========================================================
# LIST TASKS
# =========================================================

@router.get(
    "",
    response_model=TaskListResponse,
)
def list_tasks(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_tasks(
        db=db,
        current_user=current_user,
        skip=skip,
        limit=limit,
    )


# =========================================================
# GET MY ASSIGNED TASKS
# =========================================================

@router.get(
    "/my",
    response_model=TaskListResponse,
)
def get_my_assigned_tasks(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _task_role(current_user)

    if role == "ADMIN":
        raise HTTPException(
            status_code=403,
            detail=(
                "Admin does not have a personal "
                "My Tasks list."
            ),
        )

    if role not in {
        "INVESTIGATOR",
        "STATION_OFFICER",
        "CHIEF_OFFICER",
    }:
        raise HTTPException(
            status_code=403,
            detail="You cannot access My Tasks.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account is not assigned to a station.",
        )

    query = db.query(Task).filter(
        Task.assigned_to == current_user.id,
        Task.assigned_station_id == current_user.station_id,
    )

    total = query.count()

    tasks = (
        query
        .order_by(Task.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "items": tasks,
    }


# =========================================================
# GET SINGLE TASK
# =========================================================

@router.get(
    "/{task_id}",
    response_model=TaskResponse,
)
def retrieve_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_task_by_id(
        db=db,
        task_id=task_id,
        current_user=current_user,
    )


# =========================================================
# UPDATE TASK DETAILS
# =========================================================

@router.put(
    "/{task_id}",
    response_model=TaskResponse,
)
def edit_task(
    task_id: int,
    task_data: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_task(
        db=db,
        task_id=task_id,
        task_data=task_data,
        current_user=current_user,
    )


# =========================================================
# UPDATE TASK STATUS
# =========================================================

@router.patch(
    "/{task_id}/status",
    response_model=TaskResponse,
)
def change_task_status(
    task_id: int,
    status_data: TaskStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_task_status(
        db=db,
        task_id=task_id,
        new_status=status_data.status,
        completion_remarks=status_data.completion_remarks,
        current_user=current_user,
    )


# =========================================================
# GENERATE FIR TASK SUGGESTIONS
# =========================================================

@router.post(
    "/fir/{fir_id}/generate-suggestions",
    response_model=TaskGenerationResponse,
)
def generate_task_suggestions(
    fir_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return generate_fir_task_suggestions(
        db=db,
        fir_id=fir_id,
        current_user=current_user,
    )


# =========================================================
# REVIEW GENERATED TASK
# =========================================================

@router.patch(
    "/{task_id}/generation-review",
    response_model=TaskResponse,
)
def review_task_suggestion(
    task_id: int,
    review_data: TaskGenerationReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return review_generated_task(
        db=db,
        task_id=task_id,
        decision=review_data.decision,
        remarks=review_data.remarks,
        current_user=current_user,
    )


# =========================================================
# SUBMIT TASK COMPLETION
# =========================================================

@router.post(
    "/{task_id}/submit-completion",
)
async def submit_task_completion(
    task_id: int,
    completion_remarks: str = Form(...),
    records_details: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _task_role(current_user)

    if role != "INVESTIGATOR":
        raise HTTPException(
            status_code=403,
            detail=(
                "Only the assigned Investigator can "
                "submit task completion."
            ),
        )

    task = get_task_by_id(
        db=db,
        task_id=task_id,
        current_user=current_user,
    )

    if task.assigned_to != current_user.id:
        raise HTTPException(
            status_code=403,
            detail=(
                "You can submit completion only for "
                "your assigned task."
            ),
        )

    if task.status not in {
        "ASSIGNED",
        "IN_PROGRESS",
        "ON_HOLD",
    }:
        raise HTTPException(
            status_code=409,
            detail=(
                "This task cannot be submitted "
                "in its current status."
            ),
        )

    remarks = (completion_remarks or "").strip()
    records = (records_details or "").strip()

    if not remarks:
        raise HTTPException(
            status_code=422,
            detail="Completion remarks are required.",
        )

    selected_files = [
        item
        for item in (files or [])
        if item and item.filename
    ]

    if len(selected_files) > MAX_TASK_FILES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"You can upload a maximum of "
                f"{MAX_TASK_FILES} files."
            ),
        )

    # Validate every file before writing any file.
    validated_files = []

    for upload in selected_files:

        original_name = Path(
            (upload.filename or "").replace("\\", "/")
        ).name

        extension = Path(original_name).suffix.lower()

        if extension not in ALLOWED_TASK_FILES:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Only PDF, DOC, DOCX, JPG, JPEG "
                    "and PNG documents are allowed."
                ),
            )

        content = await upload.read(
            MAX_TASK_FILE_SIZE + 1
        )

        if len(content) > MAX_TASK_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail=(
                    "Each uploaded file must be 10 MB "
                    f"or smaller: {original_name}"
                ),
            )

        if not _valid_task_file_signature(
            extension,
            content,
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "The file content does not match "
                    f"its extension: {original_name}"
                ),
            )

        expected_mime = ALLOWED_TASK_FILES[extension]
        supplied_mime = (upload.content_type or "").lower()

        accepted_mimes = {
            expected_mime,
            "application/octet-stream",
        }

        if extension == ".docx":
            accepted_mimes.add("application/zip")

        if (
            supplied_mime
            and supplied_mime not in accepted_mimes
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid file type: {original_name}",
            )

        validated_files.append(
            {
                "original_filename": original_name,
                "extension": extension,
                "mime_type": expected_mime,
                "content": content,
            }
        )

    TASK_UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    saved_paths = []

    try:

        submission = TaskSubmission(
            task_id=task.id,
            submitted_by=current_user.id,
            completion_remarks=remarks,
            records_details=records or None,
        )

        db.add(submission)
        db.flush()

        attachment_rows = []

        for item in validated_files:

            stored_filename = (
                f"{uuid4().hex}{item['extension']}"
            )

            destination = (
                TASK_UPLOAD_DIR / stored_filename
            )

            destination.write_bytes(item["content"])
            saved_paths.append(destination)

            attachment = TaskAttachment(
                submission_id=submission.id,
                task_id=task.id,
                uploaded_by=current_user.id,
                original_filename=item["original_filename"],
                stored_filename=stored_filename,
                mime_type=item["mime_type"],
                file_size=len(item["content"]),
            )

            db.add(attachment)
            attachment_rows.append(attachment)

        task.status = "COMPLETED"
        task.completed_at = datetime.utcnow()
        task.completion_remarks = remarks

        record_task_audit(
            db=db,
            action="TASK_COMPLETION_SUBMITTED",
            current_user=current_user,
            task=task,
            description=(
                f"Task '{task.task_title}' completed by "
                f"Investigator. Documents uploaded: "
                f"{len(attachment_rows)}."
            ),
        )

        if (
            task.created_by is not None
            and task.created_by != current_user.id
        ):
            create_notification(
                db=db,
                recipient_user_id=task.created_by,
                station_id=task.assigned_station_id,
                created_by=current_user.id,
                notification_type="TASK_COMPLETED",
                title="Investigation Task Submitted",
                message=(
                    "Investigator submitted completion "
                    f"for task: {task.task_title}"
                ),
                related_entity_type="TASK",
                related_entity_id=task.id,
                priority="HIGH",
            )

        db.commit()

        db.refresh(submission)
        db.refresh(task)

        for attachment in attachment_rows:
            db.refresh(attachment)

        return {
            "success": True,
            "message": (
                "Task completion submitted successfully."
            ),
            "task": {
                "id": task.id,
                "status": task.status,
                "completed_at": (
                    task.completed_at.isoformat()
                    if task.completed_at
                    else None
                ),
            },
            "submission": _task_submission_payload(
                submission,
                attachment_rows,
            ),
        }

    except HTTPException:

        db.rollback()

        for path in saved_paths:
            path.unlink(missing_ok=True)

        raise

    except Exception:

        db.rollback()

        for path in saved_paths:
            path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail=(
                "Task completion submission failed. "
                "Please retry."
            ),
        )


# =========================================================
# GET TASK SUBMISSIONS
# =========================================================

@router.get(
    "/{task_id}/submissions",
)
def get_task_submissions(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # get_task_by_id enforces existing role-based visibility.
    task = get_task_by_id(
        db=db,
        task_id=task_id,
        current_user=current_user,
    )

    submissions = (
        db.query(TaskSubmission)
        .filter(
            TaskSubmission.task_id == task.id
        )
        .order_by(
            TaskSubmission.submitted_at.desc()
        )
        .all()
    )

    result = []

    for submission in submissions:

        attachments = (
            db.query(TaskAttachment)
            .filter(
                TaskAttachment.submission_id == submission.id
            )
            .order_by(
                TaskAttachment.uploaded_at.desc()
            )
            .all()
        )

        result.append(
            _task_submission_payload(
                submission,
                attachments,
            )
        )

    return {
        "task_id": task.id,
        "task_title": task.task_title,
        "status": task.status,
        "submissions": result,
    }


# =========================================================
# DOWNLOAD TASK ATTACHMENT
# =========================================================

@router.get(
    "/{task_id}/attachments/{attachment_id}/download",
)
def download_task_attachment(
    task_id: int,
    attachment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = get_task_by_id(
        db=db,
        task_id=task_id,
        current_user=current_user,
    )

    attachment = (
        db.query(TaskAttachment)
        .filter(
            TaskAttachment.id == attachment_id,
            TaskAttachment.task_id == task.id,
        )
        .first()
    )

    if attachment is None:
        raise HTTPException(
            status_code=404,
            detail="Task attachment not found.",
        )

    file_path = (
        TASK_UPLOAD_DIR / attachment.stored_filename
    )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The stored document is unavailable.",
        )

    return FileResponse(
        path=file_path,
        media_type=attachment.mime_type,
        filename=attachment.original_filename,
    )
