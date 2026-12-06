
from pathlib import Path
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.config import settings
from backend.app.database import engine
from backend.app.security.authentication import verify_access_token
from backend.app.routes.allocation_optimizer import router as allocation_optimizer_router

# =========================================================
# ROUTE IMPORTS
# =========================================================

from backend.app.routes.auth import router as auth_router
from backend.app.routes.fir import router as fir_router
from backend.app.routes.persons import router as persons_router
from backend.app.routes.vehicles import router as vehicles_router
from backend.app.routes.evidence import router as evidence_router
from backend.app.routes.linking import router as linking_router
from backend.app.routes.graph import router as graph_router
from backend.app.routes.dashboard import router as dashboard_router
from backend.app.routes.tasks import router as tasks_router
from backend.app.routes.court import router as court_router
from backend.app.routes.stations import router as stations_router
from backend.app.routes.mathematics import router as mathematics_router
from backend.app.routes.crime_patterns import router as crime_patterns_router
from backend.app.routes.intelligence import router as intelligence_router
from backend.app.routes.coordination import router as coordination_router
from backend.app.routes.legal import router as legal_router
from backend.app.routes.investigation_intelligence import (
    router as investigation_intelligence_router
)
from backend.app.routes.audit import router as audit_router
from backend.app.routes.notification import router as notifications_router
from backend.app.routes.officers import router as officers_router
from backend.app.routes.organization import router as organization_router
from backend.app.routes.account_management import (
    router as account_management_router
)
from backend.app.routes.profile import router as profile_router
from backend.app.routes.fir_documents import (
    router as fir_documents_router,
    qr_page_router,
)
from backend.app.routes.math_intelligence import (
    router as math_intelligence_router
)
from backend.app.routes.evidence_discovery import (
    router as evidence_discovery_router
)

# =========================================================
# PATH CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
ASSETS_DIR = FRONTEND_DIR / "assets"

# =========================================================
# APPLICATION CONFIGURATION
# =========================================================

app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "A Discrete Mathematics-based Police Case Linking "
        "and Cross-Station Investigation Coordination System "
        "with AI/ML Integration."
    ),
    version="1.0.0",
    debug=settings.DEBUG,
)

# =========================================================
# ROLE CONFIGURATION
# =========================================================

ADMIN_ROLE = "ADMIN"
INVESTIGATOR_ROLE = "INVESTIGATOR"

STATION_OFFICER_ROLES = {
    "STATION_OFFICER",
    "CHIEF_OFFICER",
}

# =========================================================
# HELPER FUNCTIONS
# =========================================================

def get_request_role(payload: dict) -> str:
    role = payload.get("role") or ""

    if isinstance(role, dict):
        role = role.get("value") or role.get("name") or ""

    return str(role).upper().strip()


def is_path_or_child(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def forbidden_response(message: str):
    return JSONResponse(
        status_code=403,
        content={"detail": message},
    )


def is_legal_section_endpoint(path: str) -> bool:
    return bool(
        re.fullmatch(
            r"/api/firs/\d+/legal-sections(?:/\d+/review)?",
            path,
        )
    )


# =========================================================
# CENTRAL ROLE-BASED API AUTHORIZATION
# =========================================================

@app.middleware("http")
async def enforce_role_permissions(request: Request, call_next):

    path = request.url.path
    method = request.method.upper()

    if not path.startswith("/api/"):
        return await call_next(request)

    public_paths = {
        "/api/auth/login",
        "/api/health",
    }

    if path in public_paths:
        return await call_next(request)

    if method == "OPTIONS":
        return await call_next(request)

    authorization = request.headers.get("Authorization", "")
    parts = authorization.split(" ", 1)

    # Let route-level authentication dependencies handle
    # missing or malformed Authorization headers.
    if (
        len(parts) != 2
        or parts[0].lower() != "bearer"
    ):
        return await call_next(request)

    try:
        payload = verify_access_token(parts[1])

    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )

    except Exception:
        return JSONResponse(
            status_code=401,
            content={
                "detail": "Invalid or expired authentication token."
            },
        )

    role = get_request_role(payload)

    if not role:
        return forbidden_response(
            "User role could not be identified."
        )

    # -----------------------------------------------------
    # 1. ADMIN RESTRICTIONS
    # -----------------------------------------------------

    admin_forbidden_modules = [
        "/api/persons",
        "/api/evidence",
        "/api/court",
        "/api/coordination",
        "/api/evidence-discovery",
    ]

    if role == ADMIN_ROLE:
        for prefix in admin_forbidden_modules:
            if is_path_or_child(path, prefix):
                return forbidden_response(
                    "Your role is not allowed to access this module."
                )

    # -----------------------------------------------------
    # 2. LEGAL SECTION PERMISSIONS
    # -----------------------------------------------------

    if is_legal_section_endpoint(path):

        if method in {"GET", "HEAD"}:
            return await call_next(request)

        if method == "POST":
            allowed_add_roles = {
                "ADMIN",
                "CHIEF_OFFICER",
                "STATION_OFFICER",
                "INVESTIGATOR",
            }

            if role not in allowed_add_roles:
                return forbidden_response(
                    "You are not authorized to add legal sections."
                )

            return await call_next(request)

        if method == "PATCH":
            allowed_review_roles = {
                "ADMIN",
                "CHIEF_OFFICER",
                "STATION_OFFICER",
            }

            if role not in allowed_review_roles:
                return forbidden_response(
                    "You are not authorized to review legal sections."
                )

            return await call_next(request)

    # -----------------------------------------------------
    # 3. FIR MANAGEMENT PERMISSIONS
    # -----------------------------------------------------

    if is_path_or_child(path, "/api/firs"):

        is_pdf_generation = path.endswith("/generate-pdf")

        if (
            not is_pdf_generation
            and method not in {"GET", "HEAD"}
            and role != INVESTIGATOR_ROLE
        ):
            return forbidden_response(
                "Only Investigation Officers can register or modify FIR records."
            )

    # -----------------------------------------------------
    # 4. OFFICER MANAGEMENT
    # -----------------------------------------------------

    if is_path_or_child(path, "/api/officers"):

        if role not in {
            ADMIN_ROLE,
            *STATION_OFFICER_ROLES,
        }:
            return forbidden_response(
                "Only Admin and Chief Officer can access Officer Management."
            )

    # -----------------------------------------------------
    # 5. POLICE STATION MANAGEMENT
    # -----------------------------------------------------

    if is_path_or_child(path, "/api/stations"):

        if (
            method not in {"GET", "HEAD"}
            and role != ADMIN_ROLE
        ):
            return forbidden_response(
                "Only Admin can manage Police Stations."
            )

    # -----------------------------------------------------
    # 6. CONTINUE REQUEST
    # -----------------------------------------------------

    return await call_next(request)


# =========================================================
# CORS CONFIGURATION
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# STATIC FILE CONFIGURATION
# =========================================================

if not FRONTEND_DIR.is_dir():
    raise RuntimeError(
        f"Frontend directory not found: {FRONTEND_DIR}"
    )

if not ASSETS_DIR.is_dir():
    raise RuntimeError(
        f"Frontend assets directory not found: {ASSETS_DIR}"
    )

app.mount(
    "/assets",
    StaticFiles(directory=str(ASSETS_DIR)),
    name="assets",
)

# =========================================================
# API ROUTER REGISTRATION
# =========================================================

app.include_router(auth_router)

app.include_router(fir_router)
app.include_router(persons_router)
app.include_router(vehicles_router)
app.include_router(evidence_router)

app.include_router(linking_router)
app.include_router(graph_router)
app.include_router(dashboard_router)

app.include_router(tasks_router)
app.include_router(legal_router)
app.include_router(court_router)

app.include_router(stations_router)
app.include_router(mathematics_router)
app.include_router(crime_patterns_router)
app.include_router(intelligence_router)
app.include_router(coordination_router)

app.include_router(investigation_intelligence_router)

app.include_router(audit_router)
app.include_router(notifications_router)
app.include_router(officers_router)

app.include_router(organization_router)
app.include_router(account_management_router)
app.include_router(profile_router)

app.include_router(fir_documents_router)
app.include_router(qr_page_router)

app.include_router(math_intelligence_router)
app.include_router(evidence_discovery_router)
app.include_router(allocation_optimizer_router)

# =========================================================
# FRONTEND PAGE ROUTES
# =========================================================

ALLOWED_FRONTEND_PAGES = {
    # Core pages
    "login.html",
    "dashboard.html",
    "profile.html",

    # FIR and case management
    "fir_management.html",
    "case_linking.html",
    "graph_analysis.html",

    # Coordination
    "coordination.html",
    "cross_station_coordination.html",

    # Persons and evidence
    "person_management.html",
    "evidence_management.html",

    # Legal and court
    "legal_management.html",
    "court_tracking.html",

    # Station and intelligence
    "station_management.html",
    "advanced_mathematics.html",
    "crime_patterns.html",
    "intelligence_dashboard.html",

    # Mathematical Intelligence Lab landing page
    "math_intelligence.html",

    # Seven Mathematical Intelligence modules
    "crime_information.html",
    "explainable_intelligence.html",
    "sequential_patterns.html",
    "optimization_allocation.html",
    "investigation_process.html",
    "monte_carlo_simulation.html",
    "mcda.html",

    # Existing system modules
    "audit_monitoring.html",
    "officer_management.html",
    "personnel_directory.html",
    "notification_center.html",
    "account_management.html",

    # Investigation intelligence pages
    "investigation_chain_builder.html",
    "investigation_timeline.html",
}


@app.get("/", include_in_schema=False)
def login_page():

    page_path = FRONTEND_DIR / "login.html"

    if not page_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Login page not found.",
        )

    return FileResponse(page_path)


@app.get("/pages/{page_name}", include_in_schema=False)
def frontend_pages(page_name: str):

    if page_name not in ALLOWED_FRONTEND_PAGES:
        raise HTTPException(
            status_code=404,
            detail="Frontend page not found.",
        )

    page_path = FRONTEND_DIR / page_name

    if not page_path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"Frontend page file is missing: {page_name}",
        )

    return FileResponse(page_path)


# =========================================================
# HEALTH CHECK
# =========================================================

@app.get("/api/health", tags=["Health"])
def health_check():

    try:
        with engine.connect() as connection:

            connection.execute(text("SELECT 1"))

            database_name = connection.execute(
                text("SELECT DATABASE()")
            ).scalar_one()

        return {
            "status": "healthy",
            "application": settings.APP_NAME,
            "database_status": "connected",
            "database_name": database_name,
        }

    except SQLAlchemyError as exc:

        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "database_status": "disconnected",
                "message": (
                    "Unable to connect to the MySQL database."
                ),
            },
        ) from exc


# =========================================================
# ROOT API INFORMATION
# =========================================================

@app.get("/api", tags=["System"])
def api_information():

    return {
        "application": settings.APP_NAME,
        "version": "1.0.0",
        "status": "running",
        "documentation": "/docs",
        "health_check": "/api/health",
    }
