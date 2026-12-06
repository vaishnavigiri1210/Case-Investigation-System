
import hashlib
import uuid
from pathlib import Path
from datetime import datetime

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from backend.app.database import get_db
from backend.app.models.evidence import Evidence
from backend.app.models.fir import FIR
from backend.app.models.station import Station
from backend.app.models.user import User
from backend.app.security.authentication import get_current_user
from backend.app.services.audit_service import create_audit_log

# ML Discovery module
from ai_ml.evidence_discovery import (
    discover_evidence_matches,
    get_discovery_status,
)


router = APIRouter(
    prefix="/api/evidence",
    tags=["Evidence"],
)


# =========================================================
# CONFIGURATION
# =========================================================

UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "uploads"
    / "evidence"
)

MAX_FILE_SIZE = 20 * 1024 * 1024

MAX_DISCOVERY_CANDIDATES = 500

ALLOWED_TYPES = {
    "IMAGE": {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
    },

    "VIDEO": {
        "video/mp4",
        "video/webm",
    },

    "DOCUMENT": {
        "application/pdf",
        "text/plain",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },

    "AUDIO": {
        "audio/mpeg",
        "audio/wav",
        "audio/ogg",
        "audio/mp4",
    },

    "OTHER": set(),
}


# =========================================================
# AUTHORIZATION HELPERS
# =========================================================

def get_user_role(current_user: User) -> str:
    role = current_user.role

    if hasattr(role, "value"):
        role = role.value

    return str(role).upper()


def check_evidence_role(current_user: User):

    role = get_user_role(current_user)

    if role not in {"INVESTIGATOR", "STATION_OFFICER"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access evidence.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a police station.",
        )


def check_fir_access(
    fir: FIR,
    current_user: User,
):

    check_evidence_role(current_user)

    if current_user.station_id != fir.station_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this FIR.",
        )


def check_custodian_access(
    evidence: Evidence,
    current_user: User,
):

    check_evidence_role(current_user)

    if (
        evidence.custodian_station_id
        != current_user.station_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the custodian police station can access this evidence.",
        )


# =========================================================
# COMMON HELPERS
# =========================================================

def generate_reference_number() -> str:

    date_part = datetime.now().strftime("%Y%m%d")

    unique_part = uuid.uuid4().hex[:10].upper()

    return f"EV-{date_part}-{unique_part}"


def evidence_to_dict(evidence: Evidence):

    return {
        "id": evidence.id,

        "reference_number": evidence.reference_number,

        "fir_id": evidence.fir_id,

        "custodian_station_id": evidence.custodian_station_id,

        "link_status": evidence.link_status,

        "uploaded_by": evidence.uploaded_by,

        "evidence_title": evidence.evidence_title,

        "evidence_type": evidence.evidence_type,

        "original_filename": evidence.original_filename,

        "mime_type": evidence.mime_type,

        "file_size": evidence.file_size,

        "file_hash": evidence.file_hash,

        "description": evidence.description,

        "uploaded_at": evidence.uploaded_at,

        "download_url": (
            f"/api/evidence/{evidence.id}/download"
        ),
    }


def get_fir_metadata(fir_id, db):

    if fir_id is None:
        return {}

    fir = (
        db.query(FIR)
        .filter(FIR.id == fir_id)
        .first()
    )

    if not fir:
        return {}

    return {
        "fir_title": getattr(fir, "title", None),

        "crime_type": getattr(
            fir,
            "crime_type",
            getattr(fir, "case_type", None),
        ),

        "location": getattr(
            fir,
            "incident_location",
            getattr(fir, "location", None),
        ),

        "incident_date": getattr(
            fir,
            "incident_date",
            getattr(fir, "date_of_occurrence", None),
        ),
    }


async def save_evidence_file(
    file: UploadFile,
    evidence_type: str,
):

    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name is missing.",
        )

    content_type = (
        file.content_type or "application/octet-stream"
    )

    allowed_mimes = ALLOWED_TYPES[evidence_type]

    if (
        evidence_type != "OTHER"
        and content_type not in allowed_mimes
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File type does not match the selected evidence type.",
        )

    content = await file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Maximum file size allowed is 20 MB.",
        )

    original_filename = Path(file.filename).name

    extension = Path(original_filename).suffix.lower()

    stored_filename = (
        f"{uuid.uuid4().hex}{extension}"
    )

    UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    file_path = UPLOAD_DIR / stored_filename

    file_path.write_bytes(content)

    return {
        "original_filename": original_filename,
        "stored_filename": stored_filename,
        "file_path": str(file_path),
        "mime_type": content_type,
        "file_size": len(content),
        "file_hash": hashlib.sha256(content).hexdigest(),
    }


# =========================================================
# FIR-LINKED EVIDENCE UPLOAD
# =========================================================

@router.post(
    "/upload/{fir_id}",
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    fir_id: int,
    request: Request,

    evidence_title: str = Form(...),

    evidence_type: str = Form(...),

    description: str = Form(""),

    file: UploadFile = File(...),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    check_evidence_role(current_user)

    fir = (
        db.query(FIR)
        .filter(FIR.id == fir_id)
        .first()
    )

    if not fir:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found.",
        )

    check_fir_access(fir, current_user)

    evidence_title = evidence_title.strip()

    evidence_type = evidence_type.upper().strip()

    if not evidence_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Evidence title is required.",
        )

    if evidence_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid evidence type.",
        )

    file_path = None

    try:

        saved_file = await save_evidence_file(
            file,
            evidence_type,
        )

        file_path = Path(saved_file["file_path"])

        evidence = Evidence(
            reference_number=generate_reference_number(),

            fir_id=fir.id,

            custodian_station_id=current_user.station_id,

            link_status="VERIFIED",

            uploaded_by=current_user.id,

            evidence_title=evidence_title,

            evidence_type=evidence_type,

            original_filename=saved_file["original_filename"],

            stored_filename=saved_file["stored_filename"],

            file_path=saved_file["file_path"],

            mime_type=saved_file["mime_type"],

            file_size=saved_file["file_size"],

            file_hash=saved_file["file_hash"],

            description=description.strip() or None,
        )

        db.add(evidence)

        db.flush()

        create_audit_log(
            db=db,
            action="EVIDENCE_UPLOADED",
            user_id=current_user.id,
            entity_type="EVIDENCE",
            entity_id=evidence.id,
            description=f"Evidence uploaded for FIR ID {fir.id}.",
            request=request,
        )

        db.commit()

        db.refresh(evidence)

        return {
            "message": "Evidence uploaded successfully.",

            "item": evidence_to_dict(evidence),
        }

    except Exception:

        db.rollback()

        if file_path and file_path.exists():
            file_path.unlink()

        raise

    finally:
        await file.close()


# =========================================================
# UNLINKED EVIDENCE UPLOAD
# =========================================================

@router.post(
    "/upload-unlinked",
    status_code=status.HTTP_201_CREATED,
)
async def upload_unlinked_evidence(
    request: Request,

    evidence_title: str = Form(...),

    evidence_type: str = Form(...),

    description: str = Form(""),

    file: UploadFile = File(...),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    check_evidence_role(current_user)

    evidence_title = evidence_title.strip()

    evidence_type = evidence_type.upper().strip()

    if not evidence_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Evidence title is required.",
        )

    if evidence_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid evidence type.",
        )

    file_path = None

    try:

        saved_file = await save_evidence_file(
            file,
            evidence_type,
        )

        file_path = Path(saved_file["file_path"])

        evidence = Evidence(
            reference_number=generate_reference_number(),

            fir_id=None,

            custodian_station_id=current_user.station_id,

            link_status="UNLINKED",

            uploaded_by=current_user.id,

            evidence_title=evidence_title,

            evidence_type=evidence_type,

            original_filename=saved_file["original_filename"],

            stored_filename=saved_file["stored_filename"],

            file_path=saved_file["file_path"],

            mime_type=saved_file["mime_type"],

            file_size=saved_file["file_size"],

            file_hash=saved_file["file_hash"],

            description=description.strip() or None,
        )

        db.add(evidence)

        db.flush()

        create_audit_log(
            db=db,
            action="UNLINKED_EVIDENCE_UPLOADED",
            user_id=current_user.id,
            entity_type="EVIDENCE",
            entity_id=evidence.id,
            description=(
                "Unlinked evidence uploaded. "
                f"Reference: {evidence.reference_number}"
            ),
            request=request,
        )

        db.commit()

        db.refresh(evidence)

        return {
            "message": "Unlinked evidence uploaded successfully.",

            "item": evidence_to_dict(evidence),
        }

    except Exception:

        db.rollback()

        if file_path and file_path.exists():
            file_path.unlink()

        raise

    finally:
        await file.close()


# =========================================================
# GET EVIDENCE BY FIR
# =========================================================

@router.get("/fir/{fir_id}")
def get_fir_evidence(
    fir_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    fir = (
        db.query(FIR)
        .filter(FIR.id == fir_id)
        .first()
    )

    if not fir:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="FIR not found.",
        )

    check_fir_access(fir, current_user)

    records = (
        db.query(Evidence)
        .filter(Evidence.fir_id == fir_id)
        .order_by(Evidence.uploaded_at.desc())
        .all()
    )

    return {
        "total": len(records),

        "items": [
            evidence_to_dict(item)
            for item in records
        ],
    }


# =========================================================
# GET UNLINKED EVIDENCE OF CURRENT STATION
# =========================================================

@router.get("/unlinked")
def get_unlinked_evidence(
    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    check_evidence_role(current_user)

    records = (
        db.query(Evidence)
        .filter(
            Evidence.custodian_station_id
            == current_user.station_id,

            Evidence.fir_id.is_(None),

            Evidence.link_status == "UNLINKED",
        )
        .order_by(Evidence.uploaded_at.desc())
        .all()
    )

    return {
        "total": len(records),

        "items": [
            evidence_to_dict(item)
            for item in records
        ],
    }


# =========================================================
# ALL POLICE STATIONS — EVIDENCE REGISTER
# METADATA ONLY — NO FILE ACCESS
# =========================================================

@router.get("/station-register")
def get_all_station_evidence(
    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    check_evidence_role(current_user)

    records = (
    db.query(
        Evidence,
        Station.station_name,
        FIR.fir_number,
        FIR.title,
    )
    .join(
        Station,
        Evidence.custodian_station_id == Station.id,
    )
    .outerjoin(
        FIR,
        Evidence.fir_id == FIR.id,
    )
    .filter(
        Evidence.custodian_station_id == current_user.station_id
    )
    .order_by(Evidence.uploaded_at.desc())
    .all()
)

    items = []

    for evidence, station_name, fir_number, fir_title in records:

        link_status = evidence.link_status

        if hasattr(link_status, "value"):
            link_status = link_status.value

        evidence_type = evidence.evidence_type

        if hasattr(evidence_type, "value"):
            evidence_type = evidence_type.value

        items.append({

            "id": evidence.id,

            "reference_number": evidence.reference_number,

            "evidence_title": evidence.evidence_title,

            "evidence_type": evidence_type,

            "original_filename": evidence.original_filename,

            "custodian_station_id": evidence.custodian_station_id,

            "station_name": station_name,

            "fir_id": evidence.fir_id,

            "fir_number": fir_number,

            "fir_title": fir_title,

            "link_status": link_status,

            "uploaded_at": evidence.uploaded_at,

        })

    return {
        "total": len(items),
        "items": items,
    }


# =========================================================
# ML DISCOVERY - SYSTEM STATUS
# =========================================================

@router.get("/discovery/status")
def evidence_discovery_status(
    current_user: User = Depends(get_current_user),
):

    check_evidence_role(current_user)

    return {
        "message": "Evidence Discovery Engine status.",

        "capabilities": get_discovery_status(),
    }


# =========================================================
# ML DISCOVERY - CROSS-STATION CANDIDATE SEARCH
# =========================================================

@router.post("/{evidence_id}/discover")
def discover_matching_evidence(
    evidence_id: int,

    request: Request,

    top_k: int = 10,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    check_evidence_role(current_user)

    if top_k < 1 or top_k > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="top_k must be between 1 and 50.",
        )

    # -----------------------------------------------------
    # 1. FETCH QUERY EVIDENCE
    # -----------------------------------------------------

    query_evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )

    if not query_evidence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found.",
        )

    # Only the holding station can initiate discovery
    # for its own evidence.

    check_custodian_access(
        query_evidence,
        current_user,
    )

    query_fir_metadata = get_fir_metadata(
        query_evidence.fir_id,
        db,
    )

    query_record = {
        "evidence_id": query_evidence.id,

        "reference_number": query_evidence.reference_number,

        "evidence_title": query_evidence.evidence_title,

        "description": query_evidence.description,

        "evidence_type": query_evidence.evidence_type,

        "file_path": query_evidence.file_path,

        **query_fir_metadata,
    }

    # -----------------------------------------------------
    # 2. FETCH OTHER-STATION CANDIDATES
    # -----------------------------------------------------

    candidates = (
        db.query(Evidence)
        .filter(
            Evidence.custodian_station_id
            != current_user.station_id,

            Evidence.link_status != "REJECTED",
        )
        .order_by(Evidence.uploaded_at.desc())
        .limit(MAX_DISCOVERY_CANDIDATES)
        .all()
    )

    if not candidates:

        return {
            "message": "No cross-station candidate evidence found.",

            "query_evidence_id": query_evidence.id,

            "total_candidates_checked": 0,

            "matches": [],
        }

    # -----------------------------------------------------
    # 3. COLLECT FIR METADATA
    # -----------------------------------------------------

    fir_ids = list({
        item.fir_id
        for item in candidates
        if item.fir_id is not None
    })

    fir_map = {}

    if fir_ids:

        fir_records = (
            db.query(FIR)
            .filter(FIR.id.in_(fir_ids))
            .all()
        )

        fir_map = {
            fir.id: fir
            for fir in fir_records
        }

    # -----------------------------------------------------
    # 4. PREPARE CANDIDATE DATA FOR ML ENGINE
    # -----------------------------------------------------

    candidate_records = []

    for item in candidates:

        fir = fir_map.get(item.fir_id)

        fir_metadata = {}

        if fir:

            fir_metadata = {
                "fir_title": getattr(
                    fir,
                    "title",
                    None,
                ),

                "crime_type": getattr(
                    fir,
                    "crime_type",
                    getattr(fir, "case_type", None),
                ),

                "location": getattr(
                    fir,
                    "incident_location",
                    getattr(fir, "location", None),
                ),

                "incident_date": getattr(
                    fir,
                    "incident_date",
                    getattr(fir, "date_of_occurrence", None),
                ),
            }

        candidate_records.append({

            "evidence_id": item.id,

            "reference_number": item.reference_number,

            "fir_id": item.fir_id,

            "custodian_station_id": item.custodian_station_id,

            "evidence_title": item.evidence_title,

            "description": item.description,

            "evidence_type": item.evidence_type,

            "file_path": item.file_path,

            **fir_metadata,

        })

    # -----------------------------------------------------
    # 5. RUN METADATA + VISUAL DISCOVERY
    # -----------------------------------------------------

    try:

        matches = discover_evidence_matches(
            query_evidence=query_record,

            candidate_evidence=candidate_records,

            top_k=top_k,

            min_score=0,
        )

    except Exception as exc:

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evidence discovery failed: {str(exc)}",
        )

    # -----------------------------------------------------
    # 6. AUDIT DISCOVERY OPERATION
    # -----------------------------------------------------

    create_audit_log(
        db=db,

        action="EVIDENCE_DISCOVERY_EXECUTED",

        user_id=current_user.id,

        entity_type="EVIDENCE",

        entity_id=query_evidence.id,

        description=(
            f"Cross-station ML discovery executed for "
            f"{query_evidence.reference_number}. "
            f"{len(matches)} candidates returned."
        ),

        request=request,
    )

    db.commit()

    # -----------------------------------------------------
    # 7. RETURN RANKED CANDIDATES
    # -----------------------------------------------------

    return {

        "message": "Evidence discovery completed successfully.",

        "query_evidence": {
            "id": query_evidence.id,

            "reference_number": query_evidence.reference_number,

            "evidence_title": query_evidence.evidence_title,

            "custodian_station_id": (
                query_evidence.custodian_station_id
            ),
        },

        "total_candidates_checked": len(candidates),

        "total_matches": len(matches),

        "matches": matches,

        "review_required": True,

        "automatic_fir_linking": False,

        "automatic_evidence_sharing": False,

        "warning": (
            "ML results are candidate suggestions only. "
            "Similarity scores do not establish identity, "
            "criminal involvement or a confirmed FIR link. "
            "Authorized human verification is mandatory."
        ),
    }


# =========================================================
# DOWNLOAD EVIDENCE - CUSTODIAN STATION ONLY
# =========================================================

@router.get("/{evidence_id}/download")
def download_evidence(
    evidence_id: int,

    request: Request,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found.",
        )

    check_custodian_access(
        evidence,
        current_user,
    )

    upload_root = UPLOAD_DIR.resolve()

    file_path = Path(evidence.file_path).resolve()

    if (
        file_path.parent != upload_root
        or not file_path.is_file()
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence file is unavailable.",
        )

    # Verify file integrity before download.

    actual_hash = hashlib.sha256(
        file_path.read_bytes()
    ).hexdigest()

    if (
        evidence.file_hash
        and actual_hash != evidence.file_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence integrity verification failed.",
        )

    create_audit_log(
        db=db,

        action="EVIDENCE_DOWNLOADED",

        user_id=current_user.id,

        entity_type="EVIDENCE",

        entity_id=evidence.id,

        description=(
            f"Evidence {evidence.reference_number} downloaded "
            f"by its custodian station."
        ),

        request=request,
    )

    db.commit()

    return FileResponse(
        path=str(file_path),

        filename=evidence.original_filename,

        media_type=(
            evidence.mime_type
            or "application/octet-stream"
        ),
    )

# =========================================================
# DELETE EVIDENCE - CHIEF OFFICER ONLY
# CURRENT POLICE STATION ONLY
# =========================================================

@router.delete("/{evidence_id}")
def delete_evidence(
    evidence_id: int,

    request: Request,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),
):

    # -----------------------------------------------------
    # 1. ONLY CHIEF OFFICER CAN DELETE
    # -----------------------------------------------------

    if get_user_role(current_user) != "STATION_OFFICER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Chief Officer can delete evidence.",
        )

    if current_user.station_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a police station.",
        )

    # -----------------------------------------------------
    # 2. FETCH EVIDENCE
    # -----------------------------------------------------

    evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found.",
        )

    # -----------------------------------------------------
    # 3. ONLY OWN STATION EVIDENCE CAN BE DELETED
    # -----------------------------------------------------

    if (
        evidence.custodian_station_id
        != current_user.station_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete evidence belonging to your police station.",
        )

    # -----------------------------------------------------
    # 4. VERIFY FILE LOCATION
    # -----------------------------------------------------

    file_path = None

    if evidence.file_path:

        upload_root = UPLOAD_DIR.resolve()

        candidate_path = Path(
            evidence.file_path
        ).resolve()

        if candidate_path.parent == upload_root:
            file_path = candidate_path

    evidence_id_value = evidence.id
    reference_number = evidence.reference_number

    # -----------------------------------------------------
    # 5. CREATE AUDIT LOG
    # -----------------------------------------------------

    create_audit_log(
        db=db,

        action="EVIDENCE_DELETED",

        user_id=current_user.id,

        entity_type="EVIDENCE",

        entity_id=evidence_id_value,

        description=(
            f"Evidence {reference_number} deleted "
            f"by Chief Officer of its custodian station."
        ),

        request=request,
    )

    # -----------------------------------------------------
    # 6. DELETE DATABASE RECORD
    # -----------------------------------------------------

    try:

        db.delete(evidence)

        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This evidence is linked to other records "
                "and cannot be deleted directly."
            ),
        )

    except Exception:

        db.rollback()

        raise

    # -----------------------------------------------------
    # 7. DELETE PHYSICAL FILE AFTER DB COMMIT
    # -----------------------------------------------------

    if file_path and file_path.is_file():

        try:
            file_path.unlink()

        except OSError:
            # Database record is already deleted.
            # File cleanup may need manual attention.
            pass

    return {
        "message": "Evidence deleted successfully.",

        "evidence_id": evidence_id_value,

        "reference_number": reference_number,
    }
