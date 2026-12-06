
from datetime import date
from pathlib import Path
from uuid import uuid4
import hashlib

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.security.authentication import get_current_user

from backend.app.models.court import (
    CourtCaseFIR,
    CourtDocument,
    CourtHearing,
    CourtCaseHistory,
)
from backend.app.models.fir import FIR

from backend.app.schemas.court import (
    CourtCaseCreate,
    CourtCaseUpdate,
    CourtCaseOut,
    HearingCreate,
    HearingUpdate,
    HearingOut,
    AttendanceCreate,
    AttendanceUpdate,
    AttendanceOut,
    CourtDocumentOut,
    CourtHistoryOut,
    CourtFIRMappingCreate,
)

from backend.app.services import court_service

from fastapi import Request

from backend.app.services.audit_service import create_audit_log
router = APIRouter(
    prefix="/api/court",
    tags=["Court Tracking"],
)


# =========================================================
# HELPERS
# =========================================================

def get_role(user):
    return str(getattr(user, "role", "")).upper()


def is_admin(user):
    return get_role(user) == "ADMIN"


def is_investigator(user):
    return get_role(user) == "INVESTIGATOR"


def get_court_upload_directory():
    project_root = Path(__file__).resolve().parents[3]

    upload_dir = getattr(
        settings,
        "UPLOAD_DIR",
        "uploads",
    )

    upload_root = Path(upload_dir)

    if not upload_root.is_absolute():
        upload_root = project_root / upload_root

    directory = upload_root / "court_documents"
    directory.mkdir(parents=True, exist_ok=True)

    return directory.resolve()


def get_max_upload_size():
    value = getattr(
        settings,
        "MAX_UPLOAD_SIZE_MB",
        10,
    )

    try:
        value = int(value)
    except (TypeError, ValueError):
        value = 10

    return value if value > 0 else 10


def validate_document_file(upload: UploadFile):
    allowed_extensions = {
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png",
        ".doc",
        ".docx",
    }

    filename = Path(
        upload.filename or ""
    ).name

    extension = Path(filename).suffix.lower()

    if not filename or extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=(
                "Allowed files: PDF, JPG, JPEG, PNG, DOC and DOCX."
            ),
        )

    return filename, extension


def validate_file_signature(
    content: bytes,
    extension: str,
):
    valid = False

    if extension == ".pdf":
        valid = content.startswith(b"%PDF-")

    elif extension in {".jpg", ".jpeg"}:
        valid = content.startswith(b"\xff\xd8\xff")

    elif extension == ".png":
        valid = content.startswith(
            b"\x89PNG\r\n\x1a\n"
        )

    elif extension == ".doc":
        valid = content.startswith(
            b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        )

    elif extension == ".docx":
        valid = content.startswith(b"PK\x03\x04")

    if not valid:
        raise HTTPException(
            status_code=400,
            detail="File content does not match the selected file type.",
        )


# =========================================================
# FIR OPTIONS
# =========================================================

@router.get("/fir-options")
def get_court_fir_options(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    query = db.query(FIR)

    if not is_admin(current_user):
        station_id = getattr(
            current_user,
            "station_id",
            None,
        )

        if not station_id:
            query = query.filter(FIR.id == -1)
        else:
            query = query.filter(
                FIR.station_id == station_id
            )

            if is_investigator(current_user):
                query = query.filter(
                    FIR.assigned_to == current_user.id
                )

    firs = (
        query.order_by(FIR.id.desc())
        .all()
    )

    return {
        "total": len(firs),
        "items": [
            {
                "id": fir.id,
                "fir_number": fir.fir_number,
                "title": fir.title,
                "station_id": fir.station_id,
                "incident_date": fir.incident_date,
                "status": fir.status,
            }
            for fir in firs
        ],
    }


# =========================================================
# DASHBOARD
# =========================================================

@router.get("/dashboard")
def court_dashboard(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.get_court_dashboard(
        db,
        current_user,
    )


# =========================================================
# COURT CASES
# =========================================================

@router.post(
    "/cases",
    response_model=CourtCaseOut,
    status_code=status.HTTP_201_CREATED,
)
def create_court_case(
    payload: CourtCaseCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.create_court_case(
        db,
        current_user,
        payload,
    )


@router.get("/cases")
def list_court_cases(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    items = court_service.list_court_cases(
        db,
        current_user,
    )

    return {
        "total": len(items),
        "items": items,
    }


@router.get("/cases/{court_case_id}")
def get_court_case(
    court_case_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    case = court_service.get_accessible_case(
        db,
        current_user,
        court_case_id,
    )

    fir_rows = (
        db.query(FIR)
        .join(
            CourtCaseFIR,
            CourtCaseFIR.fir_id == FIR.id,
        )
        .filter(
            CourtCaseFIR.court_case_id == case.id
        )
        .all()
    )

    return {
        "case": case,
        "firs": [
            {
                "id": fir.id,
                "fir_number": fir.fir_number,
                "title": fir.title,
                "incident_date": fir.incident_date,
                "status": fir.status,
            }
            for fir in fir_rows
        ],
    }


@router.put(
    "/cases/{court_case_id}",
    response_model=CourtCaseOut,
)
def update_court_case(
    court_case_id: int,
    payload: CourtCaseUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.update_court_case(
        db,
        current_user,
        court_case_id,
        payload,
    )


@router.post("/cases/{court_case_id}/map-firs")
def map_firs_to_court_case(
    court_case_id: int,
    payload: CourtFIRMappingCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.map_firs_to_case(
        db,
        current_user,
        court_case_id,
        payload.fir_ids,
    )


# =========================================================
# HEARINGS
# =========================================================

@router.post(
    "/cases/{court_case_id}/hearings",
    response_model=HearingOut,
    status_code=status.HTTP_201_CREATED,
)
def create_hearing(
    court_case_id: int,
    payload: HearingCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.create_hearing(
        db,
        current_user,
        court_case_id,
        payload,
    )


@router.get(
    "/cases/{court_case_id}/hearings",
    response_model=list[HearingOut],
)
def list_hearings(
    court_case_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.list_hearings(
        db,
        current_user,
        court_case_id,
    )


@router.put(
    "/hearings/{hearing_id}",
    response_model=HearingOut,
)
def update_hearing(
    hearing_id: int,
    payload: HearingUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.update_hearing(
        db,
        current_user,
        hearing_id,
        payload,
    )


# =========================================================
# ATTENDANCE
# =========================================================

@router.post(
    "/cases/{court_case_id}/attendance",
    response_model=AttendanceOut,
    status_code=status.HTTP_201_CREATED,
)
def create_attendance(
    court_case_id: int,
    payload: AttendanceCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.create_attendance(
        db,
        current_user,
        court_case_id,
        payload,
    )


@router.get(
    "/cases/{court_case_id}/attendance",
    response_model=list[AttendanceOut],
)
def list_attendance(
    court_case_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.list_attendance(
        db,
        current_user,
        court_case_id,
    )


@router.put(
    "/attendance/{attendance_id}",
    response_model=AttendanceOut,
)
def update_attendance(
    attendance_id: int,
    payload: AttendanceUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.update_attendance(
        db,
        current_user,
        attendance_id,
        payload,
    )


# =========================================================
# COURT DOCUMENTS - LIST
# =========================================================

@router.get(
    "/cases/{court_case_id}/documents",
    response_model=list[CourtDocumentOut],
)
def list_documents(
    court_case_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.list_documents(
        db,
        current_user,
        court_case_id,
    )


# =========================================================
# COURT DOCUMENTS - UPLOAD
# =========================================================

@router.post(
    "/cases/{court_case_id}/documents",
    response_model=CourtDocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    court_case_id: int,
    document_title: str = Form(
        ...,
        min_length=1,
        max_length=200,
    ),
    document_type: str = Form("OTHER"),
    hearing_id: int | None = Form(None),
    document_date: date | None = Form(None),
    description: str | None = Form(None),
    upload: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    case = court_service.get_accessible_case(
        db,
        current_user,
        court_case_id,
    )

    if is_investigator(current_user):
        raise HTTPException(
            status_code=403,
            detail="Investigators cannot upload court documents.",
        )

    allowed_types = {
        "COURT_ORDER",
        "SUMMONS",
        "WARRANT",
        "CHARGE_SHEET",
        "JUDGMENT",
        "BAIL_ORDER",
        "NOTICE",
        "APPLICATION",
        "OTHER",
    }

    document_type = document_type.strip().upper()
    document_title = document_title.strip()

    if document_type not in allowed_types:
        raise HTTPException(
            status_code=422,
            detail="Invalid court document type.",
        )

    if not document_title:
        raise HTTPException(
            status_code=422,
            detail="Document title cannot be empty.",
        )

    if hearing_id is not None:
        hearing = (
            db.query(CourtHearing)
            .filter(
                CourtHearing.id == hearing_id,
                CourtHearing.court_case_id == case.id,
            )
            .first()
        )

        if hearing is None:
            raise HTTPException(
                status_code=404,
                detail="Selected hearing does not belong to this court case.",
            )

    original_filename, extension = validate_document_file(upload)

    max_size_mb = get_max_upload_size()
    max_bytes = max_size_mb * 1024 * 1024

    stored_path = None

    try:
        content = await upload.read(max_bytes + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty.",
            )

        if len(content) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Maximum upload size is {max_size_mb} MB.",
            )

        validate_file_signature(
            content,
            extension,
        )

        stored_filename = f"{uuid4().hex}{extension}"

        directory = get_court_upload_directory()
        stored_path = directory / stored_filename

        sha256_hash = hashlib.sha256(content).hexdigest()

        stored_path.write_bytes(content)

        document = CourtDocument(
            court_case_id=case.id,
            hearing_id=hearing_id,
            document_title=document_title,
            document_type=document_type,
            original_filename=original_filename,
            stored_filename=stored_filename,
            storage_path=str(stored_path),
            mime_type=upload.content_type,
            file_size=len(content),
            sha256_hash=sha256_hash,
            document_date=document_date,
            description=description,
            uploaded_by=current_user.id,
        )

        db.add(document)
        db.flush()

        court_service.write_history(
            db=db,
            court_case_id=case.id,
            action_type="COURT_DOCUMENT_UPLOADED",
            description="Court document uploaded.",
            user_id=current_user.id,
            new_values={
                "document_title": document_title,
                "document_type": document_type,
                "sha256_hash": sha256_hash,
            },
        )

        db.commit()
        db.refresh(document)

        return document

    except HTTPException:
        db.rollback()

        if stored_path is not None and stored_path.exists():
            stored_path.unlink()

        raise

    except Exception:
        db.rollback()

        if stored_path is not None and stored_path.exists():
            stored_path.unlink()

        raise HTTPException(
            status_code=500,
            detail="Unable to upload court document.",
        )

    finally:
        await upload.close()


# =========================================================
# COURT DOCUMENTS - DOWNLOAD
# =========================================================

@router.get("/documents/{document_id}/download")
def download_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    document = (
        db.query(CourtDocument)
        .filter(
            CourtDocument.id == document_id
        )
        .first()
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Court document not found.",
        )

    court_service.get_accessible_case(
        db,
        current_user,
        document.court_case_id,
    )

    stored_path = Path(
        document.storage_path
    ).resolve()

    allowed_directory = get_court_upload_directory()

    if (
        stored_path == allowed_directory
        or allowed_directory not in stored_path.parents
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid document storage path.",
        )

    if not stored_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored document file is missing.",
        )

    create_audit_log(
        db=db,
        action="COURT_DOCUMENT_DOWNLOADED",
        user_id=current_user.id,
        entity_type="COURT_DOCUMENT",
        entity_id=document.id,
        description=(
            f"Court document downloaded for court case "
            f"ID {document.court_case_id}."
        ),
        request=request,
    )

    db.commit()

    return FileResponse(
        path=str(stored_path),
        filename=document.original_filename,
        media_type=(
            document.mime_type
            or "application/octet-stream"
        ),
    )
# =========================================================
# TIMELINE
# =========================================================

@router.get("/cases/{court_case_id}/timeline")
def court_case_timeline(
    court_case_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return court_service.get_case_timeline(
        db,
        current_user,
        court_case_id,
    )


# =========================================================
# CASE HISTORY
# =========================================================

@router.get(
    "/cases/{court_case_id}/history",
    response_model=list[CourtHistoryOut],
)
def court_case_history(
    court_case_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    court_service.get_accessible_case(
        db,
        current_user,
        court_case_id,
    )

    return (
        db.query(CourtCaseHistory)
        .filter(
            CourtCaseHistory.court_case_id == court_case_id
        )
        .order_by(
            CourtCaseHistory.performed_at.desc()
        )
        .all()
    )
