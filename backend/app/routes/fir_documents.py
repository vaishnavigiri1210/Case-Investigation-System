from __future__ import annotations

import hashlib
import io
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

import qrcode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    KeepTogether,
)

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user
from backend.app.services.audit_service import create_audit_log


router = APIRouter(tags=["FIR PDF and QR"])

qr_page_router = APIRouter(tags=["FIR QR Page"])


# =========================================================
# CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_DIR = PROJECT_ROOT / "frontend"

QR_PAGE_FILE = FRONTEND_DIR / "fir_qr.html"


# =========================================================
# HELPERS
# =========================================================

def _user_role(user: Any) -> str:
    role = getattr(user, "role", "")
    return str(getattr(role, "value", role)).upper()


def _user_id(user: Any) -> int:
    return int(user.id)


def _station_id(user: Any) -> int | None:
    value = getattr(user, "station_id", None)
    return int(value) if value is not None else None


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _accessible_fir(
    db: Session,
    fir_id: int,
    current_user: Any,
):
    """
    Preserve existing access rules:
    ADMIN: all stations.
    Other roles: own station FIRs.
    """

    role = _user_role(current_user)

    query = """
        SELECT
            f.*,
            s.station_code,
            s.station_name,
            s.district AS station_district,
            s.state AS station_state,
            s.address AS station_address,
            s.contact_number AS station_contact,
            u.full_name AS registered_by_name
        FROM firs f
        INNER JOIN stations s ON s.id = f.station_id
        LEFT JOIN users u ON u.id = f.registered_by
        WHERE f.id = :fir_id
    """

    params = {"fir_id": fir_id}

    if role != "ADMIN":
        station_id = _station_id(current_user)

        if station_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not associated with a police station."
            )

        query += " AND f.station_id = :station_id"
        params["station_id"] = station_id

    fir = db.execute(text(query), params).mappings().first()

    if not fir:
        raise HTTPException(
            status_code=404,
            detail="FIR not found or access denied."
        )

    return dict(fir)


def _format_date(value: Any) -> str:
    if value is None:
        return "Not available"

    if isinstance(value, datetime):
        return value.strftime("%d-%m-%Y %I:%M %p")

    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")

    return str(value)


def _safe(value: Any) -> str:
    if value is None or str(value).strip() == "":
        return "Not available"

    return str(value)


def _paragraph(value: Any, style: ParagraphStyle) -> Paragraph:
    from xml.sax.saxutils import escape

    return Paragraph(escape(_safe(value)), style)


# =========================================================
# FETCH RELATED RECORDS
# =========================================================

def _get_people(db: Session, fir_id: int):
    rows = db.execute(
        text("""
            SELECT
                p.full_name,
                p.alias_name,
                p.age,
                p.gender,
                p.contact_number,
                p.address,
                p.identification_reference,
                fp.person_role,
                fp.remarks
            FROM fir_persons fp
            INNER JOIN persons p ON p.id = fp.person_id
            WHERE fp.fir_id = :fir_id
            ORDER BY
                CASE fp.person_role
                    WHEN 'COMPLAINANT' THEN 1
                    WHEN 'VICTIM' THEN 2
                    WHEN 'WITNESS' THEN 3
                    WHEN 'SUSPECT' THEN 4
                    WHEN 'ACCUSED' THEN 5
                    ELSE 6
                END,
                p.full_name
        """),
        {"fir_id": fir_id}
    ).mappings().all()

    return [dict(row) for row in rows]


def _get_vehicles(db: Session, fir_id: int):
    rows = db.execute(
        text("""
            SELECT
                v.registration_number,
                v.vehicle_type,
                v.brand,
                v.model,
                v.color,
                v.description,
                fv.remarks
            FROM fir_vehicles fv
            INNER JOIN vehicles v ON v.id = fv.vehicle_id
            WHERE fv.fir_id = :fir_id
            ORDER BY v.registration_number
        """),
        {"fir_id": fir_id}
    ).mappings().all()

    return [dict(row) for row in rows]


def _get_legal_sections(db: Session, fir_id: int):
    rows = db.execute(
        text("""
            SELECT
                lp.act_name,
                lp.section_number,
                lp.section_title,
                fls.review_status,
                fls.is_applied,
                fls.suggestion_source,
                fls.remarks
            FROM fir_legal_sections fls
            INNER JOIN legal_provisions lp
                ON lp.id = fls.legal_provision_id
            WHERE fls.fir_id = :fir_id
            ORDER BY lp.act_name, lp.section_number
        """),
        {"fir_id": fir_id}
    ).mappings().all()

    return [dict(row) for row in rows]


# =========================================================
# PDF GENERATOR
# =========================================================

def _generate_fir_pdf(
    fir: dict,
    people: list[dict],
    vehicles: list[dict],
    legal_sections: list[dict],
    qr_url: str,
) -> bytes:

    buffer = io.BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=17 * mm,
        leftMargin=17 * mm,
        topMargin=15 * mm,
        bottomMargin=17 * mm,
        title=f"FIR {fir.get('fir_number', '')}",
        author="Police Case Intelligence System",
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "FIRTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=19,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#172B4D"),
        spaceAfter=4,
    )

    subtitle_style = ParagraphStyle(
        "FIRSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#526174"),
    )

    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#17365D"),
        spaceBefore=9,
        spaceAfter=5,
    )

    body_style = ParagraphStyle(
        "FIRBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        alignment=TA_LEFT,
        wordWrap="CJK",
    )

    small_style = ParagraphStyle(
        "SmallText",
        parent=body_style,
        fontSize=7,
        leading=9,
    )

    story = []

    story.append(Paragraph(
        "POLICE CASE INTELLIGENCE SYSTEM",
        title_style
    ))

    story.append(Paragraph(
        "SYSTEM-GENERATED FIR DOCUMENT • ACADEMIC PROTOTYPE",
        subtitle_style
    ))

    story.append(Spacer(1, 5 * mm))

    station_lines = [
        f"<b>{_safe(fir.get('station_name'))}</b>",
        f"Station Code: {_safe(fir.get('station_code'))}",
        f"{_safe(fir.get('station_address'))}",
        (
            f"District: {_safe(fir.get('station_district'))}, "
            f"{_safe(fir.get('station_state'))}"
        ),
        f"Contact: {_safe(fir.get('station_contact'))}",
    ]

    story.append(Paragraph(
        "<br/>".join(station_lines),
        ParagraphStyle(
            "StationHeader",
            parent=body_style,
            alignment=TA_CENTER,
            leading=12,
        )
    ))

    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("FIRST INFORMATION REPORT", title_style))

    story.append(Paragraph(
        f"FIR Number: <b>{_safe(fir.get('fir_number'))}</b>",
        ParagraphStyle(
            "FIRNumber",
            parent=body_style,
            alignment=TA_CENTER,
            fontSize=10,
            leading=14,
        )
    ))

    story.append(Spacer(1, 4 * mm))

    # -----------------------------------------------------
    # FIR BASIC INFORMATION
    # -----------------------------------------------------

    story.append(Paragraph("1. FIR INFORMATION", section_style))

    basic_rows = [
        ["FIR Number", _safe(fir.get("fir_number")),
         "Registered By", _safe(fir.get("registered_by_name"))],

        ["Case Title", _safe(fir.get("title")),
         "Incident Type", _safe(fir.get("incident_type"))],

        ["Crime Category", _safe(fir.get("crime_category")),
         "Law Regime", _safe(fir.get("law_regime"))],

        ["Incident Date", _format_date(fir.get("incident_date")),
         "Incident Time", _safe(fir.get("incident_time"))],

        ["Status", _safe(fir.get("status")),
         "Priority", _safe(fir.get("priority"))],
    ]

    basic_table = Table(
        [
            [
                _paragraph(cell, small_style)
                for cell in row
            ]
            for row in basic_rows
        ],
        colWidths=[27 * mm, 58 * mm, 27 * mm, 58 * mm],
    )

    basic_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EDF2F7")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EDF2F7")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(basic_table)

    # -----------------------------------------------------
    # INCIDENT LOCATION
    # -----------------------------------------------------

    story.append(Paragraph("2. INCIDENT LOCATION", section_style))

    location_rows = [
        ["Location", _safe(fir.get("incident_location"))],
        ["City", _safe(fir.get("city"))],
        ["District", _safe(fir.get("district"))],
        ["State", _safe(fir.get("state"))],
        ["Latitude", _safe(fir.get("latitude"))],
        ["Longitude", _safe(fir.get("longitude"))],
    ]

    location_table = Table(
        [
            [_paragraph(a, small_style), _paragraph(b, body_style)]
            for a, b in location_rows
        ],
        colWidths=[40 * mm, 130 * mm],
    )

    location_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EDF2F7")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))

    story.append(location_table)

    # -----------------------------------------------------
    # DESCRIPTION
    # -----------------------------------------------------

    story.append(Paragraph("3. INCIDENT DESCRIPTION", section_style))

    story.append(Paragraph(
        _safe(fir.get("description")),
        body_style
    ))

    story.append(Paragraph("4. MODUS OPERANDI", section_style))

    story.append(Paragraph(
        _safe(fir.get("modus_operandi")),
        body_style
    ))

    # -----------------------------------------------------
    # PERSONS
    # -----------------------------------------------------

    story.append(Paragraph("5. PERSONS ASSOCIATED WITH FIR", section_style))

    if people:
        person_data = [[
            "Name",
            "Role",
            "Age",
            "Gender",
            "Contact",
            "Address",
        ]]

        for person in people:
            person_data.append([
                _paragraph(person.get("full_name"), small_style),
                _paragraph(person.get("person_role"), small_style),
                _paragraph(person.get("age"), small_style),
                _paragraph(person.get("gender"), small_style),
                _paragraph(person.get("contact_number"), small_style),
                _paragraph(person.get("address"), small_style),
            ])

        person_table = Table(
            person_data,
            colWidths=[31 * mm, 23 * mm, 12 * mm, 19 * mm, 25 * mm, 60 * mm],
            repeatRows=1,
        )

        person_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))

        story.append(person_table)

        story.append(Spacer(1, 2 * mm))

        story.append(Paragraph(
            "Person roles are recorded as available in the system. "
            "Association with an FIR does not establish guilt.",
            small_style
        ))

    else:
        story.append(Paragraph("No associated persons recorded.", body_style))

    # -----------------------------------------------------
    # VEHICLES
    # -----------------------------------------------------

    story.append(Paragraph("6. VEHICLES", section_style))

    if vehicles:
        vehicle_data = [[
            "Registration",
            "Type",
            "Brand / Model",
            "Color",
            "Remarks",
        ]]

        for vehicle in vehicles:
            vehicle_data.append([
                _paragraph(vehicle.get("registration_number"), small_style),
                _paragraph(vehicle.get("vehicle_type"), small_style),
                _paragraph(
                    f"{_safe(vehicle.get('brand'))} / "
                    f"{_safe(vehicle.get('model'))}",
                    small_style
                ),
                _paragraph(vehicle.get("color"), small_style),
                _paragraph(vehicle.get("remarks"), small_style),
            ])

        vehicle_table = Table(
            vehicle_data,
            colWidths=[30 * mm, 25 * mm, 40 * mm, 20 * mm, 55 * mm],
            repeatRows=1,
        )

        vehicle_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))

        story.append(vehicle_table)

    else:
        story.append(Paragraph("No vehicle records available.", body_style))

    # -----------------------------------------------------
    # LEGAL SECTIONS
    # -----------------------------------------------------

    story.append(Paragraph("7. LINKED LEGAL PROVISIONS", section_style))

    if legal_sections:
        legal_data = [[
            "Act",
            "Section",
            "Title",
            "Review Status",
            "Applied",
        ]]

        for section in legal_sections:
            legal_data.append([
                _paragraph(section.get("act_name"), small_style),
                _paragraph(section.get("section_number"), small_style),
                _paragraph(section.get("section_title"), small_style),
                _paragraph(section.get("review_status"), small_style),
                _paragraph(
                    "Yes" if section.get("is_applied") else "No",
                    small_style
                ),
            ])

        legal_table = Table(
            legal_data,
            colWidths=[36 * mm, 20 * mm, 60 * mm, 30 * mm, 24 * mm],
            repeatRows=1,
        )

        legal_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))

        story.append(legal_table)

    else:
        story.append(Paragraph(
            "No linked legal provisions available.",
            body_style
        ))

    # -----------------------------------------------------
    # REMARKS
    # -----------------------------------------------------

    story.append(Paragraph("8. REMARKS", section_style))

    story.append(Paragraph(
        _safe(fir.get("remarks")),
        body_style
    ))

    # -----------------------------------------------------
    # QR CODE
    # -----------------------------------------------------

    story.append(Spacer(1, 7 * mm))
    story.append(Paragraph("9. SECURE DOCUMENT ACCESS", section_style))

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=5,
        border=3,
    )

    qr.add_data(qr_url)
    qr.make(fit=True)

    qr_image = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    qr_buffer = io.BytesIO()
    qr_image.save(qr_buffer, format="PNG")
    qr_buffer.seek(0)

    qr_flowable = Image(
        qr_buffer,
        width=30 * mm,
        height=30 * mm,
    )

    qr_table = Table(
        [[
            [
                Paragraph(
                    "Scan this QR code to open the secure FIR document page.",
                    body_style
                ),
                Spacer(1, 2 * mm),
                Paragraph(
                    "Login and authorized station access are required. "
                    "The QR code is not a public access link.",
                    small_style
                ),
            ],
            qr_flowable,
        ]],
        colWidths=[125 * mm, 40 * mm],
    )

    qr_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))

    story.append(qr_table)

    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph(
        "This is a system-generated academic prototype document. "
        "It is not an official government-issued FIR form, certified copy, "
        "digital signature, or proof of authenticity.",
        small_style
    ))

    story.append(Paragraph(
        f"Generated on: {datetime.now().strftime('%d-%m-%Y %I:%M %p')}",
        small_style
    ))

    def add_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(
            17 * mm,
            9 * mm,
            "Police Case Intelligence System • Confidential"
        )
        canvas.drawRightString(
            A4[0] - 17 * mm,
            9 * mm,
            f"Page {doc.page}"
        )
        canvas.restoreState()

    document.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    buffer.seek(0)
    return buffer.getvalue()


# =========================================================
# GET PDF FOR DOCUMENT
# =========================================================

def _get_document(
    db: Session,
    document_id: int,
    current_user: Any,
):
    row = db.execute(
        text("""
            SELECT
                id,
                fir_id,
                token_hash,
                is_active
            FROM fir_documents
            WHERE id = :document_id
        """),
        {"document_id": document_id}
    ).mappings().first()

    if not row or not row["is_active"]:
        raise HTTPException(
            status_code=404,
            detail="Document not found or revoked."
        )

    fir = _accessible_fir(
        db,
        int(row["fir_id"]),
        current_user
    )

    return dict(row), fir


def _make_pdf_response(
    db: Session,
    document_id: int,
    current_user: Any,
    request: Request,
):
    document_row, fir = _get_document(
        db,
        document_id,
        current_user
    )

    people = _get_people(db, int(fir["id"]))
    vehicles = _get_vehicles(db, int(fir["id"]))
    legal_sections = _get_legal_sections(db, int(fir["id"]))

    # The token is never stored in plain text.
    # QR URL is constructed at generation time and stored as a hash only.
    # Existing QR token is recovered only from the QR URL in generated PDF
    # during the initial generation response.
    raise HTTPException(
        status_code=409,
        detail="Use the QR token URL to access this document."
    )


# =========================================================
# GENERATE PDF AND QR TOKEN
# =========================================================

@router.post("/api/firs/{fir_id}/generate-pdf")
def generate_fir_pdf(
    fir_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Any = Depends(get_current_user),
):
    fir = _accessible_fir(db, fir_id, current_user)

    raw_token = secrets.token_urlsafe(48)
    token_hash = _hash_token(raw_token)

    result = db.execute(
        text("""
            INSERT INTO fir_documents
                (fir_id, generated_by, token_hash, is_active)
            VALUES
                (:fir_id, :generated_by, :token_hash, TRUE)
        """),
        {
            "fir_id": fir_id,
            "generated_by": _user_id(current_user),
            "token_hash": token_hash,
        }
    )

    document_id = result.lastrowid

    db.flush()

    # The public-facing URL contains only an unguessable locator.
    # Authentication is still required to retrieve the PDF.
    qr_url = str(request.base_url).rstrip("/") + "/fir-qr?token=" + raw_token

    people = _get_people(db, fir_id)
    vehicles = _get_vehicles(db, fir_id)
    legal_sections = _get_legal_sections(db, fir_id)

    pdf_bytes = _generate_fir_pdf(
        fir,
        people,
        vehicles,
        legal_sections,
        qr_url,
    )

    create_audit_log(
        db=db,
        action="FIR_PDF_GENERATED",
        user_id=_user_id(current_user),
        entity_type="FIR_DOCUMENT",
        entity_id=int(document_id),
        description=f"PDF generated for FIR {fir.get('fir_number')}",
        request=request,
    )

    db.commit()

    headers = {
        "Content-Disposition": (
            f'inline; filename="FIR_{fir_id}.pdf"'
        ),
        "Cache-Control": "no-store",
        "X-FIR-Document-ID": str(document_id),
    }

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers=headers,
    )


# =========================================================
# QR TOKEN: AUTHENTICATED PDF ACCESS
# =========================================================

@router.get("/api/fir-documents/qr/{token}/pdf")
def get_pdf_by_qr_token(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Any = Depends(get_current_user),
):
    token_hash = _hash_token(token)

    row = db.execute(
        text("""
            SELECT
                id,
                fir_id,
                is_active
            FROM fir_documents
            WHERE token_hash = :token_hash
            LIMIT 1
        """),
        {"token_hash": token_hash}
    ).mappings().first()

    if not row or not row["is_active"]:
        raise HTTPException(
            status_code=404,
            detail="Invalid or revoked QR document."
        )

    fir = _accessible_fir(
        db,
        int(row["fir_id"]),
        current_user
    )

    people = _get_people(db, int(fir["id"]))
    vehicles = _get_vehicles(db, int(fir["id"]))
    legal_sections = _get_legal_sections(db, int(fir["id"]))

    # Keep the existing token in the regenerated PDF.
    qr_url = str(request.base_url).rstrip("/") + "/fir-qr?token=" + token

    pdf_bytes = _generate_fir_pdf(
        fir,
        people,
        vehicles,
        legal_sections,
        qr_url,
    )

    create_audit_log(
        db=db,
        action="FIR_PDF_VIEWED",
        user_id=_user_id(current_user),
        entity_type="FIR_DOCUMENT",
        entity_id=int(row["id"]),
        description=f"QR PDF accessed for FIR {fir.get('fir_number')}",
        request=request,
    )

    db.commit()

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="FIR_{fir["id"]}.pdf"'
            ),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# =========================================================
# REVOKE DOCUMENT QR
# =========================================================

@router.delete("/api/fir-documents/{document_id}")
def revoke_fir_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Any = Depends(get_current_user),
):
    row = db.execute(
        text("""
            SELECT id, fir_id, is_active
            FROM fir_documents
            WHERE id = :document_id
        """),
        {"document_id": document_id}
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    _accessible_fir(
        db,
        int(row["fir_id"]),
        current_user
    )

    db.execute(
        text("""
            UPDATE fir_documents
            SET
                is_active = FALSE,
                revoked_at = NOW()
            WHERE id = :document_id
        """),
        {"document_id": document_id}
    )

    create_audit_log(
        db=db,
        action="FIR_QR_REVOKED",
        user_id=_user_id(current_user),
        entity_type="FIR_DOCUMENT",
        entity_id=document_id,
        description="FIR QR document access revoked.",
        request=request,
    )

    db.commit()

    return {
        "success": True,
        "message": "QR document access revoked successfully."
    }


# =========================================================
# QR LANDING PAGE
# =========================================================

@qr_page_router.get("/fir-qr")
def fir_qr_landing_page():
    if not QR_PAGE_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="FIR QR page is not installed."
        )

    return FileResponse(
        QR_PAGE_FILE,
        media_type="text/html"
    )