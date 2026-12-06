
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session, selectinload
from sqlalchemy import or_

from backend.app.mathematics.graph_algorithms import Graph
from backend.app.models.case_link import CaseLink
from backend.app.models.fir import FIR


# =========================================================
# COMMON HELPERS
# =========================================================

def _enum_value(value: Any) -> str:
    """Normalize SQLAlchemy Enum or string values."""

    value = getattr(value, "value", value)

    return str(value).upper().strip() if value is not None else ""


def _safe_float(value: Any) -> Optional[float]:
    """Convert Decimal/numeric values safely."""

    if value is None:
        return None

    try:
        return float(value)

    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> Optional[int]:
    """Convert numeric IDs safely."""

    if value is None:
        return None

    try:
        return int(value)

    except (TypeError, ValueError):
        return None


def _add_node(
    graph: Graph,
    nodes: Dict[str, Dict[str, Any]],
    node_id: str,
    label: str,
    node_type: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Add a unique Cytoscape-compatible node."""

    if node_id in nodes:
        return

    graph.add_node(node_id)

    data = {
        "id": node_id,
        "label": label,
        "type": node_type,
    }

    if details:
        data.update(details)

    nodes[node_id] = {
        "data": data
    }


def _add_edge(
    graph: Graph,
    edges: List[Dict[str, Any]],
    existing_edges: Set[Tuple[str, str, str]],
    source: str,
    target: str,
    edge_type: str,
    status: str = "RELATIONSHIP",
    math_score: Optional[float] = None,
    ml_score: Optional[float] = None,
) -> None:
    """Add one unique undirected relationship."""

    if source == target:
        return

    pair = tuple(sorted((source, target)))

    key = (
        pair[0],
        pair[1],
        edge_type,
    )

    if key in existing_edges:
        return

    existing_edges.add(key)

    graph.add_edge(source, target)

    edge_data = {
        "id": f"EDGE:{len(edges) + 1}",
        "source": source,
        "target": target,
        "type": edge_type,
        "status": status,
    }

    if math_score is not None:
        edge_data["math_score"] = math_score

    if ml_score is not None:
        edge_data["ml_score"] = ml_score

    edges.append({
        "data": edge_data
    })


# =========================================================
# ROLE BASED FIR QUERY
#
# ADMIN:
#   All FIRs.
#   Optional station filter is allowed.
#
# CHIEF_OFFICER / STATION_OFFICER:
#   Own station FIRs only.
#
# INVESTIGATOR:
#   Assigned FIRs only.
#
# IMPORTANT:
#   user_id and role must come from authenticated backend
#   current_user, never directly from request query params.
# =========================================================

def _get_scoped_fir_query(
    db: Session,
    station_id: Optional[int],
    user_id: Optional[int],
    role: str,
):

    role = _enum_value(role)

    query = db.query(FIR)

    # -----------------------------------------------------
    # ADMIN
    # -----------------------------------------------------

    if role == "ADMIN":

        if station_id is not None:

            query = query.filter(
                FIR.station_id == station_id
            )

        return query

    # -----------------------------------------------------
    # CHIEF OFFICER / STATION OFFICER
    # -----------------------------------------------------

    if role in {
        "CHIEF_OFFICER",
        "STATION_OFFICER",
    }:

        if station_id is None:
            return query.filter(False)

        # Own station only.
        # Never allow another station_id to override scope.
        return query.filter(
            FIR.station_id == station_id
        )

    # -----------------------------------------------------
    # INVESTIGATOR
    # -----------------------------------------------------

    if role == "INVESTIGATOR":

        if user_id is None:
            return query.filter(False)

        # Assigned FIRs only.
        # Station ID is intentionally ignored.
        return query.filter(
            FIR.assigned_to == user_id
        )

    # -----------------------------------------------------
    # UNKNOWN ROLE
    # -----------------------------------------------------

    return query.filter(False)


# =========================================================
# BUILD DATABASE-BACKED INVESTIGATION GRAPH
# =========================================================

def build_case_graph(
    db: Session,
    station_id: Optional[int] = None,
    include_pending: bool = False,
    user_id: Optional[int] = None,
    role: str = "ADMIN",
):
    """
    Build graph data using actual database relationships.

    ADMIN:
        All FIRs, or selected station FIRs.

    CHIEF_OFFICER / STATION_OFFICER:
        Only own station FIRs.

    INVESTIGATOR:
        Only FIRs assigned to their user account.

    Accepted cross-station links:
        External FIR shown as restricted node only.

    Pending links:
        Included only when both FIRs are visible.
    """

    graph = Graph()

    nodes: Dict[str, Dict[str, Any]] = {}

    edges: List[Dict[str, Any]] = []

    existing_edges: Set[
        Tuple[str, str, str]
    ] = set()

    role = _enum_value(role)

    # -----------------------------------------------------
    # 1. FETCH FIRs ACCORDING TO ROLE
    # -----------------------------------------------------

    query = _get_scoped_fir_query(
        db=db,
        station_id=station_id,
        user_id=user_id,
        role=role,
    )

    query = query.options(

        selectinload(FIR.fir_persons),

        selectinload(FIR.fir_vehicles),

        selectinload(FIR.evidence_records),

        selectinload(FIR.station),

    )

    fir_records = (
        query
        .order_by(FIR.id.asc())
        .all()
    )

    included_fir_ids = {
        int(fir.id)
        for fir in fir_records
    }

    # -----------------------------------------------------
    # 2. FIR NODES AND STATION RELATIONSHIPS
    # -----------------------------------------------------

    for fir in fir_records:

        fir_id = int(fir.id)

        fir_node_id = f"FIR:{fir_id}"

        fir_number = getattr(
            fir,
            "fir_number",
            None,
        )

        label = str(
            fir_number or f"FIR #{fir_id}"
        )

        fir_station_id = _safe_int(
            getattr(fir, "station_id", None)
        )

        _add_node(
            graph,
            nodes,
            fir_node_id,
            label,
            "FIR",
            {
                "fir_id": fir_id,

                "fir_number": label,

                "title": getattr(
                    fir,
                    "title",
                    None,
                ),

                "incident_type": getattr(
                    fir,
                    "incident_type",
                    None,
                ),

                "crime_category": getattr(
                    fir,
                    "crime_category",
                    None,
                ),

                "incident_location": getattr(
                    fir,
                    "incident_location",
                    None,
                ),

                "status": _enum_value(
                    getattr(fir, "status", None)
                ),

                "priority": _enum_value(
                    getattr(fir, "priority", None)
                ),

                "station_id": fir_station_id,

                "incident_date": (
                    fir.incident_date.isoformat()
                    if getattr(fir, "incident_date", None)
                    else None
                ),
            },
        )

        # -------------------------------------------------
        # STATION NODE
        # -------------------------------------------------

        if fir_station_id is not None:

            station_node_id = (
                f"STATION:{fir_station_id}"
            )

            station = getattr(
                fir,
                "station",
                None,
            )

            station_label = (
                getattr(station, "station_name", None)
                or f"Station #{fir_station_id}"
            )

            _add_node(
                graph,
                nodes,
                station_node_id,
                str(station_label),
                "STATION",
                {
                    "station_id": fir_station_id,
                },
            )

            _add_edge(
                graph,
                edges,
                existing_edges,
                fir_node_id,
                station_node_id,
                "STATION_RELATION",
            )

    # -----------------------------------------------------
    # 3. PERSON NODES
    # -----------------------------------------------------

    for fir in fir_records:

        fir_node_id = f"FIR:{fir.id}"

        relations = (
            getattr(fir, "fir_persons", None) or []
        )

        for relation in relations:

            person = getattr(
                relation,
                "person",
                None,
            )

            if (
                person is None
                or getattr(person, "id", None) is None
            ):
                continue

            person_id = int(person.id)

            person_node_id = (
                f"PERSON:{person_id}"
            )

            person_name = (
                getattr(person, "full_name", None)
                or f"Person #{person_id}"
            )

            _add_node(
                graph,
                nodes,
                person_node_id,
                str(person_name),
                "PERSON",
                {
                    "person_id": person_id,

                    "full_name": str(person_name),

                    "person_role": _enum_value(
                        getattr(
                            relation,
                            "person_role",
                            None,
                        )
                    ),

                    "age": getattr(
                        person,
                        "age",
                        None,
                    ),

                    "gender": getattr(
                        person,
                        "gender",
                        None,
                    ),
                },
            )

            _add_edge(
                graph,
                edges,
                existing_edges,
                fir_node_id,
                person_node_id,
                "PERSON_RELATION",
                status=(
                    _enum_value(
                        getattr(
                            relation,
                            "person_role",
                            None,
                        )
                    )
                    or "RELATIONSHIP"
                ),
            )

    # -----------------------------------------------------
    # 4. VEHICLE NODES
    # -----------------------------------------------------

    for fir in fir_records:

        fir_node_id = f"FIR:{fir.id}"

        relations = (
            getattr(fir, "fir_vehicles", None) or []
        )

        for relation in relations:

            vehicle = getattr(
                relation,
                "vehicle",
                None,
            )

            if (
                vehicle is None
                or getattr(vehicle, "id", None) is None
            ):
                continue

            vehicle_id = int(vehicle.id)

            vehicle_node_id = (
                f"VEHICLE:{vehicle_id}"
            )

            registration = (
                getattr(
                    vehicle,
                    "registration_number",
                    None,
                )
                or f"Vehicle #{vehicle_id}"
            )

            _add_node(
                graph,
                nodes,
                vehicle_node_id,
                str(registration),
                "VEHICLE",
                {
                    "vehicle_id": vehicle_id,

                    "registration_number": str(
                        registration
                    ),

                    "vehicle_type": getattr(
                        vehicle,
                        "vehicle_type",
                        None,
                    ),

                    "brand": getattr(
                        vehicle,
                        "brand",
                        None,
                    ),

                    "model": getattr(
                        vehicle,
                        "model",
                        None,
                    ),

                    "color": getattr(
                        vehicle,
                        "color",
                        None,
                    ),
                },
            )

            _add_edge(
                graph,
                edges,
                existing_edges,
                fir_node_id,
                vehicle_node_id,
                "VEHICLE_RELATION",
            )

    # -----------------------------------------------------
    # 5. EVIDENCE NODES
    # -----------------------------------------------------

    for fir in fir_records:

        fir_node_id = f"FIR:{fir.id}"

        evidence_records = (
            getattr(
                fir,
                "evidence_records",
                None,
            ) or []
        )

        for evidence in evidence_records:

            evidence_id = getattr(
                evidence,
                "id",
                None,
            )

            if evidence_id is None:
                continue

            evidence_id = int(evidence_id)

            evidence_node_id = (
                f"EVIDENCE:{evidence_id}"
            )

            _add_node(
                graph,
                nodes,
                evidence_node_id,
                f"Evidence #{evidence_id}",
                "EVIDENCE",
                {
                    "evidence_id": evidence_id,
                },
            )

            _add_edge(
                graph,
                edges,
                existing_edges,
                fir_node_id,
                evidence_node_id,
                "EVIDENCE_RELATION",
            )

    # -----------------------------------------------------
    # 6. CASE LINKS
    #
    # Accepted external links:
    #   Restricted external FIR node.
    #
    # Pending links:
    #   Both FIRs must be in the authorized graph.
    # -----------------------------------------------------

    if included_fir_ids:

        relevant_links_query = (
            db.query(CaseLink)
            .filter(
                or_(
                    CaseLink.fir_id_1.in_(
                        included_fir_ids
                    ),

                    CaseLink.fir_id_2.in_(
                        included_fir_ids
                    ),
                )
            )
            .order_by(CaseLink.id.asc())
        )

        case_links = relevant_links_query.all()

    else:
        case_links = []

    for link in case_links:

        fir_id_1 = int(link.fir_id_1)

        fir_id_2 = int(link.fir_id_2)

        status = _enum_value(
            link.review_status
        )

        is_accepted = status == "ACCEPTED"

        is_pending = status in {
            "PENDING",
            "NEEDS_MORE_INFORMATION",
        }

        # Exclude rejected and unsupported statuses.
        if not is_accepted and not (
            include_pending and is_pending
        ):
            continue

        first_visible = (
            fir_id_1 in included_fir_ids
        )

        second_visible = (
            fir_id_2 in included_fir_ids
        )

        if not first_visible and not second_visible:
            continue

        first_node = f"FIR:{fir_id_1}"

        second_node = f"FIR:{fir_id_2}"

        # -------------------------------------------------
        # CROSS-STATION / EXTERNAL FIR
        # -------------------------------------------------

        if first_visible != second_visible:

            # Pending external FIR details must never appear.
            if not is_accepted:
                continue

            if first_visible:

                external_id = fir_id_2

                first_node = f"FIR:{fir_id_1}"

                second_node = (
                    f"FIR_EXTERNAL:{external_id}"
                )

            else:

                external_id = fir_id_1

                first_node = (
                    f"FIR_EXTERNAL:{external_id}"
                )

                second_node = f"FIR:{fir_id_2}"

            external_node_id = (
                f"FIR_EXTERNAL:{external_id}"
            )

            _add_node(
                graph,
                nodes,
                external_node_id,
                "External FIR (Restricted)",
                "EXTERNAL_FIR",
                {
                    "restricted": True,
                },
            )

        # -------------------------------------------------
        # ADD CASE LINK EDGE
        # -------------------------------------------------

        _add_edge(
            graph,
            edges,
            existing_edges,
            first_node,
            second_node,
            "CASE_LINK",
            status=status,
            math_score=_safe_float(
                getattr(link, "math_score", None)
            ),
            ml_score=_safe_float(
                getattr(link, "ml_score", None)
            ),
        )

    return graph, nodes, edges


# =========================================================
# COMPLETE GRAPH ANALYSIS
# =========================================================

def get_graph_analysis(
    db: Session,
    station_id: Optional[int] = None,
    include_pending: bool = False,
    start_fir_id: Optional[int] = None,
    user_id: Optional[int] = None,
    role: str = "ADMIN",
) -> Dict[str, Any]:
    """
    Build the graph and calculate graph-theory results.

    The caller MUST pass role and user_id from the
    authenticated current_user, not client-supplied values.
    """

    role = _enum_value(role)

    graph, nodes, edges = build_case_graph(
        db=db,
        station_id=station_id,
        include_pending=include_pending,
        user_id=user_id,
        role=role,
    )

    node_list = list(nodes.values())

    edge_list = edges

    # -----------------------------------------------------
    # CONNECTED COMPONENTS
    # -----------------------------------------------------

    components = graph.connected_components()

    component_details = [

        {
            "component_id": index,

            "node_count": len(component),

            "nodes": list(component),
        }

        for index, component in enumerate(
            components,
            start=1,
        )
    ]

    # -----------------------------------------------------
    # ARTICULATION POINTS
    # -----------------------------------------------------

    articulation_ids = graph.articulation_points()

    articulation_details = [

        {
            "id": node_id,

            "label": (
                nodes.get(node_id, {})
                .get("data", {})
                .get("label", node_id)
            ),

            "type": (
                nodes.get(node_id, {})
                .get("data", {})
                .get("type", "UNKNOWN")
            ),
        }

        for node_id in articulation_ids
    ]

    # -----------------------------------------------------
    # BRIDGES
    # -----------------------------------------------------

    bridge_pairs = graph.bridges()

    bridge_details = [

        {
            "source": source,

            "target": target,
        }

        for source, target in bridge_pairs
    ]

    # -----------------------------------------------------
    # BFS / DFS
    # Only for FIRs present in authorized graph.
    # -----------------------------------------------------

    start_node = (
        f"FIR:{int(start_fir_id)}"
        if start_fir_id is not None
        else None
    )

    if start_node is not None and start_node in nodes:

        bfs_result = graph.bfs(start_node)

        dfs_result = graph.dfs(start_node)

    else:

        bfs_result = []

        dfs_result = []

    # -----------------------------------------------------
    # NODE TYPE COUNTS
    # -----------------------------------------------------

    node_type_counts: Dict[str, int] = {}

    for node in node_list:

        node_type = node["data"]["type"]

        node_type_counts[node_type] = (
            node_type_counts.get(node_type, 0) + 1
        )

    # -----------------------------------------------------
    # EDGE TYPE COUNTS
    # -----------------------------------------------------

    edge_type_counts: Dict[str, int] = {}

    for edge in edge_list:

        edge_type = edge["data"]["type"]

        edge_type_counts[edge_type] = (
            edge_type_counts.get(edge_type, 0) + 1
        )

    # -----------------------------------------------------
    # ACCEPTED / PENDING CASE LINKS
    # -----------------------------------------------------

    accepted_links = sum(

        1
        for edge in edge_list

        if (
            edge["data"]["type"] == "CASE_LINK"

            and edge["data"]["status"] == "ACCEPTED"
        )
    )

    pending_links = sum(

        1
        for edge in edge_list

        if (
            edge["data"]["type"] == "CASE_LINK"

            and edge["data"]["status"] in {
                "PENDING",
                "NEEDS_MORE_INFORMATION",
            }
        )
    )

    # -----------------------------------------------------
    # RESPONSE
    # -----------------------------------------------------

    return {

        "nodes": node_list,

        "edges": edge_list,

        "total_nodes": len(node_list),

        "total_edges": len(edge_list),

        "node_count": len(node_list),

        "edge_count": len(edge_list),

        "total_components": len(components),

        "component_count": len(components),

        "connected_components": components,

        "components": component_details,

        "articulation_points": articulation_ids,

        "articulation_point_count": len(
            articulation_ids
        ),

        "articulation_details": articulation_details,

        "bridges": bridge_details,

        "bridge_count": len(bridge_details),

        "bfs": bfs_result,

        "dfs": dfs_result,

        "start_fir_id": start_fir_id,

        "node_type_counts": node_type_counts,

        "edge_type_counts": edge_type_counts,

        "accepted_case_links": accepted_links,

        "pending_case_links": pending_links,

        "scope": {

            "role": role,

            "station_id": (
                station_id
                if role in {
                    "ADMIN",
                    "CHIEF_OFFICER",
                    "STATION_OFFICER",
                }
                else None
            ),

            "user_id": (
                user_id
                if role == "INVESTIGATOR"
                else None
            ),
        },

        "message": (
            "Graph analysis completed. Relationships are "
            "investigative indicators only and do not establish "
            "guilt or criminal intent."
        ),
    }
