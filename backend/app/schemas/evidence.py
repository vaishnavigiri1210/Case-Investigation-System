
from datetime import datetime
from typing import Optional, Literal

from pydantic import BaseModel, ConfigDict


EvidenceType = Literal[
    "IMAGE",
    "VIDEO",
    "DOCUMENT",
    "AUDIO",
    "OTHER",
]


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fir_id: Optional[int] = None
    uploaded_by: int
    evidence_title: str
    evidence_type: str
    original_filename: str
    stored_filename: str
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    file_hash: Optional[str] = None
    description: Optional[str] = None
    uploaded_at: datetime
    download_url: Optional[str] = None


class EvidenceListResponse(BaseModel):
    total: int
    items: list[EvidenceResponse]
