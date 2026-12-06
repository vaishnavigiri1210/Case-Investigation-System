
"""
POLICE CASE INTELLIGENCE SYSTEM
Graph Analysis API

File:
    backend/app/routes/graph.py

Endpoint:
    GET /api/graph/analysis

Supported roles:
    ADMIN
    STATION_OFFICER
    INVESTIGATOR

Graph service:
    backend.app.services.graph_service.get_graph_analysis

Frontend:
    frontend/graph_analysis.html
    frontend/assets/js/graph.js

Security:
    - Admin can inspect all stations or filter by station.
    - Station Officer can inspect only their own station.
    - Investigator can inspect only FIRs assigned to them.
    - Accepted cross-station links may show restricted external FIR nodes.
    - Pending external FIR details are never exposed.
"""

import logging

from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)

from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.security.authentication import get_current_user
from backend.app.services.graph_service import get_graph_analysis


# =========================================================
# LOGGER
# =========================================================

logger = logging.getLogger(__name__)


# =========================================================
# ROUTER
# =========================================================

router = APIRouter(
    prefix="/api/graph",
    tags=["Graph Analysis"],
)


# =========================================================
# COMMON HELPERS
# =========================================================

def normalize_role(user: User) -> str:
    """
    Safely normalize SQLAlchemy Enum or string role.
    """

    role = getattr(user, "role", None)

    role = getattr(role, "value", role)

    return str(role or "").strip().upper()


def get_user_id(user: User) -> int:
    """
    Return a valid authenticated user ID.
    """

    user_id = getattr(user, "id", None)

    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticated user.",
        )

    if user_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticated user.",
        )

    return user_id


def get_user_station_id(user: User) -> Optional[int]:
    """
    Safely read the user's assigned police station.
    """

    station_id = getattr(user, "station_id", None)

    if station_id is None:
        return None

    try:
        station_id = int(station_id)
    except (TypeError, ValueError):
        return None

    return station_id if station_id > 0 else None


def validate_graph_result(result: dict) -> dict:
    """
    Ensure the graph service returned a usable response.

    Keep the response format compatible with graph.js.
    """

    if not isinstance(result, dict):
        raise RuntimeError(
            "Graph service returned an invalid response."
        )

    nodes = result.get("nodes", [])
    edges = result.get("edges", [])

    if not isinstance(nodes, list):
        raise RuntimeError(
            "Graph nodes must be a list."
        )

    if not isinstance(edges, list):
        raise RuntimeError(
            "Graph edges must be a list."
        )

    # Validate Cytoscape node structure.
    for node in nodes:

        if not isinstance(node, dict):
            raise RuntimeError(
                "Invalid graph node structure."
            )

        data = node.get("data")

        if not isinstance(data, dict):
            raise RuntimeError(
                "Graph node data is missing."
            )

        if not data.get("id"):
            raise RuntimeError(
                "Graph node ID is missing."
            )

        if not data.get("type"):
            raise RuntimeError(
                "Graph node type is missing."
            )

    # Validate Cytoscape edge structure.
    for edge in edges:

        if not isinstance(edge, dict):
            raise RuntimeError(
                "Invalid graph edge structure."
            )

        data = edge.get("data")

        if not isinstance(data, dict):
            raise RuntimeError(
                "Graph edge data is missing."
            )

        if not data.get("id"):
            raise RuntimeError(
                "Graph edge ID is missing."
            )

        if not data.get("source") or not data.get("target"):
            raise RuntimeError(
                "Graph edge endpoints are missing."
            )

    return result


# =========================================================
# GRAPH ANALYSIS ENDPOINT
# =========================================================

@router.get(
    "/analysis",
    summary="Generate authorized investigation graph",
    description=(
        "Generates a Cytoscape-compatible graph using authorized "
        "FIR, person, vehicle, evidence and case-link relationships."
    ),
)
def graph_analysis(

    # -----------------------------------------------------
    # QUERY PARAMETERS
    # -----------------------------------------------------

    station_id: Optional[int] = Query(
        default=None,
        gt=0,
        description=(
            "Optional police station filter. "
            "Only ADMIN can use this filter."
        ),
    ),

    start_fir_id: Optional[int] = Query(
        default=None,
        gt=0,
        description=(
            "Optional authorized FIR ID for BFS and DFS traversal."
        ),
    ),

    include_pending: bool = Query(
        default=False,
        description=(
            "Include pending case links between FIRs already "
            "visible in the user's authorized graph."
        ),
    ),

    # -----------------------------------------------------
    # DEPENDENCIES
    # -----------------------------------------------------

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user),

):
    """
    Generate graph analysis for the authenticated user.

    ADMIN:
        - All FIRs.
        - Optional station filter.

    STATION_OFFICER:
        - Own station FIRs only.
        - Browser-supplied station_id is ignored.

    INVESTIGATOR:
        - FIRs assigned to the authenticated investigator.
        - Browser-supplied station_id is ignored.

    Returns:
        {
            "status": "success",
            "station_id": null,
            "role": "ADMIN",
            "analysis": {
                "nodes": [],
                "edges": [],
                "total_nodes": 0,
                "total_edges": 0,
                "connected_components": [],
                "articulation_points": [],
                "bridges": [],
                "bfs": [],
                "dfs": []
            }
        }
    """

    # =====================================================
    # 1. AUTHENTICATED USER VALIDATION
    # =====================================================

    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    user_id = get_user_id(current_user)

    role = normalize_role(current_user)

    user_station_id = get_user_station_id(current_user)


    # =====================================================
    # 2. ROLE-BASED ACCESS CONTROL
    # =====================================================

    authorized_station_id = None

    if role == "ADMIN":

        # ADMIN can see all stations.
        # If station_id is supplied, the service filters
        # FIRs to that selected station.

        authorized_station_id = station_id


    elif role == "STATION_OFFICER":

        # Station Officer can only see their own station.

        if user_station_id is None:

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Your account is not assigned "
                    "to a police station."
                ),
            )

        # Never trust the station_id supplied by frontend.

        authorized_station_id = user_station_id


    elif role == "INVESTIGATOR":

        # Investigator visibility is controlled by
        # FIR.assigned_to == current_user.id in graph_service.

        # Do not force station filtering here.
        # An investigator's authorized FIRs are determined
        # by assignment, not by browser-supplied station_id.

        authorized_station_id = None


    else:

        logger.warning(
            "Unauthorized graph access attempt. "
            "User ID: %s, Role: %s",
            user_id,
            role,
        )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not authorized to access Graph Analysis."
            ),
        )


    # =====================================================
    # 3. GRAPH SERVICE ROLE MAPPING
    # =====================================================

    # The current graph_service.py supports:
    # ADMIN, STATION_OFFICER and INVESTIGATOR.
    #
    # Pass the same supported role to avoid changing
    # the existing graph service implementation.

    service_role = role


    # =====================================================
    # 4. GENERATE GRAPH ANALYSIS
    # =====================================================

    try:

        result = get_graph_analysis(

            db=db,

            station_id=authorized_station_id,

            include_pending=include_pending,

            start_fir_id=start_fir_id,

            user_id=user_id,

            role=service_role,

        )


        # =================================================
        # 5. VALIDATE SERVICE RESPONSE
        # =================================================

        result = validate_graph_result(result)


        # =================================================
        # 6. AUTHORIZED STARTING FIR VALIDATION
        # =================================================

        # Only an FIR node included in the authorized graph
        # can be used as the BFS/DFS starting node.

        visible_fir_ids = set()

        for node in result.get("nodes", []):

            node_data = node.get("data", {})

            if node_data.get("type") != "FIR":
                continue

            fir_id = node_data.get("fir_id")

            if fir_id is None:
                continue

            try:
                visible_fir_ids.add(int(fir_id))
            except (TypeError, ValueError):
                continue


        if (
            start_fir_id is not None
            and int(start_fir_id) not in visible_fir_ids
        ):

            # Do not disclose whether the requested FIR exists
            # outside the user's authorized scope.

            result["bfs"] = []
            result["dfs"] = []

            result["start_fir_id"] = None

            result["traversal_message"] = (
                "The selected FIR is not available "
                "in your authorized graph."
            )

        else:

            result["traversal_message"] = (
                "BFS and DFS traversal completed "
                "for the selected authorized FIR."
                if start_fir_id is not None
                else "Select a starting FIR to run BFS and DFS."
            )


        # =================================================
        # 7. RESPONSE METADATA
        # =================================================

        result["access_scope"] = {

            "role": role,

            "station_id": authorized_station_id,

            "investigator_user_id": (
                user_id
                if role == "INVESTIGATOR"
                else None
            ),

            "include_pending": include_pending,

            "start_fir_id": (
                int(start_fir_id)
                if (
                    start_fir_id is not None
                    and int(start_fir_id) in visible_fir_ids
                )
                else None
            ),

        }


        # =================================================
        # 8. RESPONSE
        # =================================================

        return {

            "status": "success",

            "message": (
                "Graph analysis generated successfully."
            ),

            "station_id": authorized_station_id,

            "role": role,

            "analysis": result,

            "safety_notice": (
                "Graph connections and mathematical relationships "
                "are investigative indicators only. They do not "
                "establish identity, guilt, criminal intent, or "
                "a confirmed relationship. Human verification "
                "is required."
            ),

        }


    # =====================================================
    # 9. ERROR HANDLING
    # =====================================================

    except HTTPException:

        raise


    except Exception:

        # Full exception goes only to backend logs.
        # Do not send SQL details, table names, file paths,
        # stack traces or internal exception messages to browser.

        logger.exception(
            "Graph Analysis failed. User ID: %s, Role: %s",
            user_id,
            role,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Graph Analysis could not be completed. "
                "Please check the backend logs."
            ),
        )
