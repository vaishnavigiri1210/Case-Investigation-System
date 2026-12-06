
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user
from backend.app.models.user import User

from backend.app.mathematics.advanced_engine import (
    set_operations,
    analyze_relation,
    analyze_combinatorics,
    analyze_graph,
    fibonacci_sequence,
    linear_recurrence,
    truth_table,
)


router = APIRouter(
    prefix="/api/mathematics",
    tags=["Advanced Discrete Mathematics"],
)


def handle_error(error):
    raise HTTPException(
        status_code=422,
        detail=str(error),
    )


@router.get("/overview")
def mathematics_overview(
    current_user: User = Depends(get_current_user),
):
    return {
        "module": "Advanced Discrete Mathematics Engine",
        "available_algorithms": [
            "Set Theory",
            "Relation Properties",
            "Equivalence Relations",
            "Combinatorics",
            "Graph Traversal",
            "Shortest Path",
            "Recurrence Relations",
            "Propositional Logic",
        ],
        "purpose": (
            "Academic analytical support. Mathematical outputs "
            "are not proof of guilt or criminal involvement."
        ),
    }


@router.post("/sets")
def calculate_sets(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        return set_operations(
            data.get("set_a", []),
            data.get("set_b", []),
        )
    except Exception as error:
        handle_error(error)


@router.post("/relations")
def calculate_relations(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        return analyze_relation(
            data.get("elements", []),
            data.get("pairs", []),
        )
    except Exception as error:
        handle_error(error)


@router.post("/combinatorics")
def calculate_combinatorics(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        n = int(data.get("n"))
        r = int(data.get("r"))

        if n > 10000:
            raise ValueError("n cannot exceed 10000.")

        return analyze_combinatorics(n, r)
    except Exception as error:
        handle_error(error)


@router.post("/graph")
def calculate_graph(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        return analyze_graph(
            nodes=data.get("nodes", []),
            edges=data.get("edges", []),
            start=data.get("start"),
            target=data.get("target"),
            directed=bool(data.get("directed", False)),
        )
    except Exception as error:
        handle_error(error)


@router.post("/recurrence/fibonacci")
def calculate_fibonacci(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        return {
            "type": "FIBONACCI",
            "sequence": fibonacci_sequence(
                int(data.get("count", 10))
            ),
        }
    except Exception as error:
        handle_error(error)


@router.post("/recurrence/linear")
def calculate_linear_recurrence(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        return {
            "type": "LINEAR_RECURRENCE",
            "sequence": linear_recurrence(
                data.get("initial_values", []),
                data.get("coefficients", []),
                int(data.get("count", 10)),
            ),
        }
    except Exception as error:
        handle_error(error)


@router.post("/logic/truth-table")
def calculate_truth_table(
    data: dict,
    current_user: User = Depends(get_current_user),
):
    try:
        return truth_table(
            data.get("expression", ""),
            data.get("variables", []),
        )
    except Exception as error:
        handle_error(error)
