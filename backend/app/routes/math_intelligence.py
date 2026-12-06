from typing import Any, Dict, List, Optional
import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.security.authentication import get_current_user

from backend.app.models.task import Task
from backend.app.models.user import User
from datetime import datetime

from backend.app.models.allocation_recommendation import (
    AllocationRecommendation,
)
from backend.app.services.mathematical_intelligence import (
    get_lab_overview,
    get_scoped_tasks,
    crime_information_analysis,
    explain_case_links,
    sequential_pattern_analysis,
    investigator_workload_analysis,
    recommend_task_allocation,
    investigation_process_analysis,
    monte_carlo_workload_simulation,
    calculate_ahp_weights,
    calculate_topsis,
)


router = APIRouter(
    prefix="/api/math-intelligence",
    tags=["Mathematical and Intelligence Lab"],
)


# ============================================================
# COMMON HELPERS
# ============================================================

def get_role(user) -> str:
    role = getattr(user, "role", None)

    if hasattr(role, "value"):
        role = role.value

    return str(role or "").upper().strip()


def enum_value(value) -> str:
    if hasattr(value, "value"):
        value = value.value

    return str(value or "").upper().strip()


def is_admin(user) -> bool:
    return get_role(user) == "ADMIN"


def is_station_officer(user) -> bool:
    return get_role(user) in {
        "STATION_OFFICER",
        "CHIEF_OFFICER",
    }


def is_investigator(user) -> bool:
    return get_role(user) == "INVESTIGATOR"


def is_chief_officer(user) -> bool:
    role = get_role(user)

    return (
        role == "CHIEF_OFFICER"
        or (
            role == "STATION_OFFICER"
            and bool(getattr(user, "is_chief_officer", False))
        )
    )


def require_analysis_permission(user):
    if not (
        is_admin(user)
        or is_station_officer(user)
        or is_investigator(user)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access the Mathematical Intelligence Lab.",
        )

    if not is_admin(user) and not getattr(user, "station_id", None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not linked to a police station.",
        )

    return user


def require_criteria_permission(user):
    if not (
        is_station_officer(user)
        or is_investigator(user)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Station Officers and Investigators can modify analysis criteria.",
        )

    return user


def require_allocation_approval_permission(user):
    if not (
        is_admin(user)
        or is_station_officer(user)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin or Station Officer can approve task allocation.",
        )

    if not is_admin(user) and not getattr(user, "station_id", None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not linked to a police station.",
        )

    return user

def require_optimization_run_permission(user):
    if not (
        is_admin(user)
        or is_station_officer(user)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Only Admin or Station Officer can generate "
                "task allocation recommendations."
            ),
        )

    if not is_admin(user) and not getattr(user, "station_id", None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not linked to a police station.",
        )

    return user

def require_save_permission(user):
    if not is_chief_officer(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Chief Officers can save or modify persistent lab settings.",
        )

    return user


def success_response(module: str, data: Any) -> Dict[str, Any]:
    return {
        "success": True,
        "module": module,
        "data": data,
    }


def handle_service_error(exc: Exception, module_name: str):
    if isinstance(exc, HTTPException):
        raise exc

    if isinstance(exc, PermissionError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )

    if isinstance(exc, (ValueError, TypeError)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"{module_name} failed due to an internal server error.",
    )


def is_active_task(task) -> bool:
    return enum_value(
        getattr(task, "status", None)
    ) not in {
        "COMPLETED",
        "CANCELLED",
        "CLOSED",
    }


# ============================================================
# REQUEST MODELS
# ============================================================

class MonteCarloRequest(BaseModel):
    """
    Monte Carlo simulation request.

    Supports:
      - simulations / iterations
      - task_count / additional_tasks
      - average_task_duration_days / average_task_days
      - duration_variation_percent
      - deadline_days
      - investigator availability
      - random seed
    """

    model_config = ConfigDict(extra="ignore")

    simulations: Optional[int] = Field(
        default=None,
        ge=100,
        le=100000,
    )

    iterations: Optional[int] = Field(
        default=None,
        ge=100,
        le=100000,
    )

    task_count: Optional[int] = Field(
        default=None,
        ge=0,
        le=10000,
    )

    average_task_duration_days: Optional[float] = Field(
        default=None,
        gt=0,
        le=365,
    )

    average_task_days: Optional[float] = Field(
        default=None,
        gt=0,
        le=365,
    )

    duration_variation_percent: Optional[float] = Field(
        default=30.0,
        ge=0,
        le=200,
    )

    deadline_days: Optional[float] = Field(
        default=30,
        gt=0,
        le=3650,
    )

    additional_tasks: int = Field(
        default=0,
        ge=0,
        le=10000,
    )

    scenario: Optional[str] = Field(
        default=None,
        max_length=100,
    )

    seed: Optional[int] = None

    availability_by_investigator: Optional[Dict[int, float]] = None

    def get_iterations(self) -> int:
        if self.iterations is not None:
            return self.iterations

        if self.simulations is not None:
            return self.simulations

        return 5000

    def get_average_task_days(self) -> float:
        if self.average_task_duration_days is not None:
            return self.average_task_duration_days

        if self.average_task_days is not None:
            return self.average_task_days

        return 3.0


class AHPRequest(BaseModel):
    criteria: List[str] = Field(
        min_length=2,
        max_length=10,
    )

    comparison_matrix: List[List[float]]


class TOPSISRequest(BaseModel):
    alternatives: List[str] = Field(
        min_length=2,
        max_length=100,
    )

    criteria: List[str] = Field(
        min_length=2,
        max_length=10,
    )

    decision_matrix: List[List[float]]

    weights: List[float]

    criteria_types: Optional[List[str]] = None


class OptimizationCriteriaRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_tasks_per_investigator: int = Field(
        default=10,
        ge=1,
        le=100,
    )

    priority_weight: float = Field(
        default=60,
        ge=0,
        le=100,
    )

    deadline_weight: float = Field(
        default=40,
        ge=0,
        le=100,
    )

    allocation_strategy: str = Field(
        default="balanced",
        min_length=1,
        max_length=30,
    )


class AllocationApprovalRequest(BaseModel):
    task_id: int = Field(gt=0)
    investigator_id: int = Field(gt=0)
    remarks: Optional[str] = Field(
        default=None,
        max_length=1000,)


# ============================================================
# LAB OVERVIEW
# ============================================================

@router.get("/overview")
def mathematical_lab_overview(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = get_lab_overview(db, current_user)

        return success_response(
            "Mathematical Intelligence Lab Overview",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Mathematical lab overview")


# ============================================================
# MODULE 1: CRIME INFORMATION THEORY
# ============================================================

@router.get("/crime-information")
def crime_information_theory(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = crime_information_analysis(db, current_user)

        return success_response(
            "Crime Information Theory",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Crime information analysis")


# ============================================================
# MODULE 2: EXPLAINABLE CRIME INTELLIGENCE
# ============================================================

@router.get("/explainability")
def explainable_crime_intelligence(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = explain_case_links(db, current_user)

        return success_response(
            "Explainable Crime Intelligence",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Explainability analysis")


# ============================================================
# MODULE 3: SEQUENTIAL PATTERN ANALYSIS
# ============================================================

@router.get("/sequential-patterns")
def sequential_patterns(
    min_support: int = Query(
        default=2,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = sequential_pattern_analysis(
            db,
            current_user,
            min_support=min_support,
        )

        return success_response(
            "Sequential Pattern Analysis",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Sequential pattern analysis")


# ============================================================
# MODULE 4: RESOURCE ALLOCATION
# ============================================================


def build_optimization_overview(
      db: Session,
    current_user,
    max_tasks_per_investigator: int = 10,
    priority_weight: float = 60,
    deadline_weight: float = 40,
    allocation_strategy: str = "balanced",
    generate_recommendations: bool = False,
    persist_recommendations: bool = False,
):
    workload_result = investigator_workload_analysis(
        db,
        current_user,
    )

    workload = workload_result.get("workload", [])

    recommendation_result = {
        "assignments": [],
        "skipped_tasks": [],
        "skipped_tasks_count": 0,
        "final_workload": {},
        "capacity_per_investigator": max_tasks_per_investigator,
        "criteria_applied": False,
        "method": "capacity_constrained_min_cost_bipartite_matching",
        "allocation_run_id": None,
        "persistence_status": "NOT_GENERATED",
    }

    if generate_recommendations:
        require_optimization_run_permission(current_user)

        recommendation_result = recommend_task_allocation(
            db=db,
    user=current_user,
    max_tasks_per_investigator=max_tasks_per_investigator,
    priority_weight=priority_weight,
    deadline_weight=deadline_weight,
    persist=persist_recommendations,
    allocation_strategy=allocation_strategy,
        )

    recommendations = recommendation_result.get(
        "assignments",
        [],
    )

    scoped_tasks = get_scoped_tasks(
        db,
        current_user,
    )

    active_tasks = sum(
        1
        for task in scoped_tasks
        if is_active_task(task)
    )

    completed_tasks = sum(
        1
        for task in scoped_tasks
        if enum_value(getattr(task, "status", None)) == "COMPLETED"
    )

    now = datetime.utcnow()

    overdue_tasks = sum(
        1
        for task in scoped_tasks
        if (
            is_active_task(task)
            and task.due_date is not None
            and (
                task.due_date.replace(tzinfo=None)
                if task.due_date.tzinfo
                else task.due_date
            ) < now
        )
    )

    pending_query = (
        db.query(AllocationRecommendation)
        .join(
            Task,
            Task.id == AllocationRecommendation.task_id,
        )
        .filter(
            AllocationRecommendation.decision_status == "PENDING"
        )
    )

    if not is_admin(current_user):
        pending_query = pending_query.filter(
            Task.assigned_station_id == current_user.station_id
        )

    pending_allocations_count = pending_query.count()
    method = recommendation_result.get(
        "method",
        "capacity_constrained_min_cost_bipartite_matching",
    )

    return {
        "status": "success",

        "summary": {
            "total_tasks": workload_result.get("total_tasks", 0),
            "total_investigators": workload_result.get(
                "total_investigators",
                0,
            ),
            "active_tasks": active_tasks,
            "completed_tasks": completed_tasks,
            "recommendation_count": len(recommendations),
            "skipped_tasks_count": recommendation_result.get(
                "skipped_tasks_count",
                0,
            ),
        },

        "workload": workload,
        "recommendations": recommendations,

        "optimization_result": {
            "method": method,
            "recommendations_count": len(recommendations),
            "skipped_tasks": recommendation_result.get(
                "skipped_tasks",
                [],
            ),
            "skipped_tasks_count": recommendation_result.get(
                "skipped_tasks_count",
                0,
            ),
            "final_workload": recommendation_result.get(
                "final_workload",
                {},
            ),
            "capacity_per_investigator": recommendation_result.get(
                "capacity_per_investigator",
                max_tasks_per_investigator,
            ),
            "criteria_applied": recommendation_result.get(
                "criteria_applied",
                False,
            ),
            "allocation_run_id": recommendation_result.get(
                "allocation_run_id"
            ),
            "persistence_status": recommendation_result.get(
                "persistence_status",
                "NOT_GENERATED",
            ),
            "note": (
                "Recommendations are advisory. "
                "No task is assigned automatically."
            ),
        },

        "permissions": {
            "can_run": (
                is_admin(current_user)
                or is_station_officer(current_user)
            ),
            "can_change_criteria": (
                is_station_officer(current_user)
                or is_investigator(current_user)
            ),
            "can_approve_allocation": (
                is_admin(current_user)
                or is_station_officer(current_user)
            ),
            "can_save": is_chief_officer(current_user),
        },

        "criteria": {
            "method": method,
            "priority_weight": priority_weight,
            "deadline_weight": deadline_weight,
            "max_tasks_per_investigator": (
                max_tasks_per_investigator
            ),
            "criteria_applied": recommendation_result.get(
                "criteria_applied",
                False,
            ),
            "allocation_strategy": allocation_strategy,
            "description": (
                "The allocation engine uses capacity-constrained "
                "weighted bipartite matching. Station eligibility "
                "and investigator capacity are hard constraints. "
                "Priority, deadline proximity and existing workload "
                "influence recommendation ranking. Existing task "
                "assignments are preserved. Final assignment requires "
                "authorized officer approval."
            ),
        },
    }

@router.get("/resource-allocation")
def resource_allocation_analysis(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = build_optimization_overview(
            db=db,
            current_user=current_user,
            generate_recommendations=False,
        )

        return success_response(
            "Investigation Resource Allocation",
            result,
        )

    except Exception as exc:
        handle_service_error(
            exc,
            "Resource allocation analysis",
        )


@router.get("/optimization")
def optimization_overview(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = build_optimization_overview(
            db=db,
            current_user=current_user,
            generate_recommendations=False,
        )

        return success_response(
            "Investigation Resource Optimization",
            result,
        )

    except Exception as exc:
        handle_service_error(
            exc,
            "Optimization overview",
        )



@router.post("/resource-allocation/recommendations")
def resource_allocation_recommendations(
    request: OptimizationCriteriaRequest = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_optimization_run_permission(current_user)

    if request is None:
        request = OptimizationCriteriaRequest()

    try:
        result = recommend_task_allocation(
            db=db,
            user=current_user,
            max_tasks_per_investigator=(
                request.max_tasks_per_investigator
            ),
            priority_weight=request.priority_weight,
            deadline_weight=request.deadline_weight,
            persist=True,
            allocation_strategy=request.allocation_strategy.strip().lower(),
        )

        db.commit()

        return success_response(
            "Task Allocation Recommendations",
            result,
        )

    except Exception as exc:
        db.rollback()
        handle_service_error(
            exc,
            "Task allocation recommendations",
        )

# ============================================================
# OPTIMIZATION FRONTEND COMPATIBILITY ENDPOINTS
# ============================================================

# @router.get("/optimization")
# def optimization_overview(
#     db: Session = Depends(get_db),
#     current_user=Depends(get_current_user),
# ):
#     require_analysis_permission(current_user)

#     try:
#         result = build_optimization_overview(
#             db,
#             current_user,
#         )

#         return success_response(
#             "Investigation Resource Optimization",
#             result,
#         )

#     except Exception as exc:
#         handle_service_error(exc, "Optimization overview")



@router.post("/optimization/run")
def run_optimization(
    request: OptimizationCriteriaRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_optimization_run_permission(current_user)

    strategy = request.allocation_strategy.strip().lower()

    if strategy not in {"balanced", "priority", "deadline"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Allocation strategy must be balanced, "
                "priority or deadline."
            ),
        )

    if request.priority_weight + request.deadline_weight <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "At least one allocation weight must be greater than zero."
            ),
        )

    priority_weight = request.priority_weight
    deadline_weight = request.deadline_weight

    if strategy == "priority":
        priority_weight = 100
        deadline_weight = 0

    elif strategy == "deadline":
        priority_weight = 0
        deadline_weight = 100

    else:
        total_weight = priority_weight + deadline_weight

        priority_weight = (
            priority_weight / total_weight
        ) * 100

        deadline_weight = (
            deadline_weight / total_weight
        ) * 100

    try:
        result = build_optimization_overview(
            db=db,
            current_user=current_user,
            max_tasks_per_investigator=(
                request.max_tasks_per_investigator
            ),
            priority_weight=priority_weight,
            deadline_weight=deadline_weight,
            allocation_strategy=strategy,
            generate_recommendations=True,
            persist_recommendations=True,
        )

        optimization_result = result.get(
            "optimization_result",
            {},
        )

        criteria_applied = optimization_result.get(
            "criteria_applied",
            False,
        )

        result["criteria_submitted"] = {
            "max_tasks_per_investigator": (
                request.max_tasks_per_investigator
            ),
            "priority_weight": priority_weight,
            "deadline_weight": deadline_weight,
            "allocation_strategy": strategy,
        }

        result["criteria_applied"] = criteria_applied

        result["notice"] = (
            "Optimization completed. Recommendations were saved "
            "and are waiting for authorized approval."
            if criteria_applied
            else (
                "The service did not confirm that all submitted "
                "criteria were applied. Review the result before "
                "using these recommendations."
            )
        )

        db.commit()

        return success_response(
            "Capacity-Constrained Task Optimization",
            result,
        )

    except Exception as exc:
        db.rollback()
        handle_service_error(
            exc,
            "Optimization execution",
        )


# ============================================================
# ALLOCATION APPROVAL
# ============================================================
@router.post("/allocation/approve")
def approve_task_allocation(
    request: AllocationApprovalRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_allocation_approval_permission(current_user)

    try:
        task = (
            db.query(Task)
            .filter(Task.id == request.task_id)
            .with_for_update()
            .first()
        )

        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )

        if (
            not is_admin(current_user)
            and task.assigned_station_id != current_user.station_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This task is outside your station scope.",
            )

        if task.assigned_to is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Task is already assigned.",
            )

        if enum_value(task.status) != "CREATED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only CREATED tasks can be assigned.",
            )

        if (
            enum_value(getattr(task, "generation_source", None)) == "AUTO"
            and enum_value(getattr(task, "generation_status", None))
            != "APPROVED"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Automatic task suggestion must be approved "
                    "before allocation."
                ),
            )

        investigator = (
            db.query(User)
            .filter(
                User.id == request.investigator_id,
                User.is_active.is_(True),
                User.role == "INVESTIGATOR",
            )
            .first()
        )

        if investigator is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active investigator not found.",
            )

        if investigator.station_id != task.assigned_station_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Investigator must belong to the task's "
                    "assigned station."
                ),
            )

        recommendation = (
            db.query(AllocationRecommendation)
            .filter(
                AllocationRecommendation.task_id == task.id,
                AllocationRecommendation.recommended_investigator_id
                == investigator.id,
                AllocationRecommendation.decision_status == "PENDING",
            )
            .order_by(
                AllocationRecommendation.created_at.desc()
            )
            .with_for_update()
            .first()
        )

        if recommendation is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "No pending allocation recommendation exists "
                    "for this task and investigator."
                ),
            )

        # Assignment happens only after authorized approval.
        task.assigned_to = investigator.id
        task.status = "ASSIGNED"

        recommendation.decision_status = "APPROVED"
        recommendation.decided_by = current_user.id
        recommendation.decided_at = datetime.utcnow()
        recommendation.remarks = request.remarks

        db.commit()
        db.refresh(task)

        return success_response(
            "Task Allocation Approval",
            {
                "task_id": task.id,
                "task_title": task.task_title,
                "assigned_station_id": task.assigned_station_id,
                "assigned_to": investigator.id,
                "investigator_name": investigator.full_name,
                "status": enum_value(task.status),
                "decision_status": "APPROVED",
                "recommendation_id": recommendation.id,
                "message": (
                    "The recommended task allocation was approved "
                    "and saved."
                ),
            },
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Task allocation approval failed. "
                "No assignment was confirmed."
            ),
        )

# ============================================================
# MODULE 5: INVESTIGATION PROCESS MINING
# ============================================================

@router.get("/process-mining")
def investigation_process_mining(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        result = investigation_process_analysis(
            db,
            current_user,
        )

        return success_response(
            "Investigation Process Mining",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Investigation process mining")


# ============================================================
# MODULE 6: MONTE CARLO SIMULATION
# ============================================================

def execute_monte_carlo(
    db: Session,
    current_user,
    request: MonteCarloRequest,
):
    require_analysis_permission(current_user)

    provided_fields = getattr(
        request,
        "model_fields_set",
        set(),
    )

    if (
        "task_count" in provided_fields
        and "additional_tasks" in provided_fields
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Provide either task_count (total tasks) "
                "or additional_tasks (extra tasks), not both."
            ),
        )

    iterations = request.get_iterations()
    average_task_days = request.get_average_task_days()

    scoped_tasks = get_scoped_tasks(
        db,
        current_user,
    )

    actual_active_task_count = sum(
        1
        for task in scoped_tasks
        if is_active_task(task)
    )

    if request.task_count is not None:
        if request.task_count < actual_active_task_count:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Requested task count cannot be lower than "
                    "the number of active tasks in your permitted scope."
                ),
            )

        additional_tasks = (
            request.task_count - actual_active_task_count
        )

    else:
        additional_tasks = request.additional_tasks

    variation = (
        request.duration_variation_percent
        if request.duration_variation_percent is not None
        else 30.0
    )

    availability = request.availability_by_investigator or {}

    for investigator_id, probability in availability.items():
        if investigator_id <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Investigator IDs must be positive.",
            )

        if not math.isfinite(probability) or not 0.05 <= probability <= 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Investigator availability must be between "
                    "0.05 and 1.0."
                ),
            )

    result = monte_carlo_workload_simulation(
        db,
        current_user,
        simulations=iterations,
        additional_tasks=additional_tasks,
        average_task_days=average_task_days,
        deadline_days=request.deadline_days or 30,
        seed=request.seed,
        duration_variation_percent=variation,
        availability_by_investigator=availability,
    )

    result["permissions"] = {
        "can_run": True,
    }

    result["scenario"] = request.scenario

    result["notice"] = (
        "Monte Carlo simulation uses the supplied duration variation "
        "and investigator availability values. Where availability "
        "values are not supplied, the service's documented default "
        "assumption is used. Results are estimates, not guarantees."
    )

    return result


@router.get("/monte-carlo")
def monte_carlo_overview(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    try:
        request = MonteCarloRequest(
            iterations=5000,
            deadline_days=30,
            duration_variation_percent=30,
        )

        result = execute_monte_carlo(
            db,
            current_user,
            request,
        )

        return success_response(
            "Monte Carlo Workload Simulation",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Monte Carlo overview")


@router.post("/monte-carlo")
def monte_carlo_simulation(
    request: MonteCarloRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        result = execute_monte_carlo(
            db,
            current_user,
            request,
        )

        return success_response(
            "Monte Carlo Workload Simulation",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Monte Carlo simulation")


@router.post("/monte-carlo/run")
def run_monte_carlo_simulation(
    request: MonteCarloRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        result = execute_monte_carlo(
            db,
            current_user,
            request,
        )

        return success_response(
            "Monte Carlo Workload Simulation",
            result,
        )

    except Exception as exc:
        handle_service_error(exc, "Monte Carlo simulation")


# ============================================================
# MODULE 7: MULTI-CRITERIA DECISION ANALYSIS - AHP
# ============================================================

@router.post("/mcda/ahp")
def calculate_ahp(
    request: AHPRequest,
    current_user=Depends(get_current_user),
):
    require_criteria_permission(current_user)

    criteria = [
        str(item).strip()
        for item in request.criteria
    ]

    if any(not item for item in criteria):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Criteria names cannot be empty.",
        )

    if len({item.casefold() for item in criteria}) != len(criteria):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Criteria names must be unique.",
        )

    matrix = request.comparison_matrix
    criteria_count = len(criteria)

    if len(matrix) != criteria_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="AHP matrix row count must match the criteria count.",
        )

    for row_index, row in enumerate(matrix):
        if len(row) != criteria_count:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="AHP comparison matrix must be square.",
            )

        for value in row:
            if not math.isfinite(value) or value <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="AHP values must be positive finite numbers.",
                )

        if not math.isclose(row[row_index], 1.0, rel_tol=1e-6):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="AHP diagonal values must be 1.",
            )

    for i in range(criteria_count):
        for j in range(criteria_count):
            if not math.isclose(
                matrix[i][j] * matrix[j][i],
                1.0,
                rel_tol=1e-4,
                abs_tol=1e-4,
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="AHP matrix must be reciprocal.",
                )

    try:
        result = calculate_ahp_weights(matrix)

        return success_response(
            "AHP Criteria Weight Calculation",
            {
                "criteria": criteria,
                "result": result,
                "method": (
                    "Normalized column average priority vector "
                    "with Consistency Ratio"
                ),
            },
        )

    except Exception as exc:
        handle_service_error(exc, "AHP calculation")


# ============================================================
# MODULE 8: MULTI-CRITERIA DECISION ANALYSIS - TOPSIS
# ============================================================

@router.post("/mcda/topsis")
def calculate_topsis_ranking(
    request: TOPSISRequest,
    current_user=Depends(get_current_user),
):
    require_criteria_permission(current_user)

    alternatives = [
        str(item).strip()
        for item in request.alternatives
    ]

    criteria = [
        str(item).strip()
        for item in request.criteria
    ]

    if any(not item for item in alternatives):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Alternative names cannot be empty.",
        )

    if any(not item for item in criteria):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Criteria names cannot be empty.",
        )

    if len({item.casefold() for item in alternatives}) != len(alternatives):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Alternative names must be unique.",
        )

    if len({item.casefold() for item in criteria}) != len(criteria):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Criteria names must be unique.",
        )

    matrix = request.decision_matrix
    weights = request.weights

    alternative_count = len(alternatives)
    criteria_count = len(criteria)

    if len(matrix) != alternative_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Decision matrix row count must match alternatives count.",
        )

    for row in matrix:
        if len(row) != criteria_count:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Each decision matrix row must match criteria count.",
            )

        for value in row:
            if not math.isfinite(value):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Decision matrix values must be finite numbers.",
                )

    if len(weights) != criteria_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Number of weights must match the criteria count.",
        )

    for weight in weights:
        if not math.isfinite(weight) or weight < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Weights must be non-negative finite numbers.",
            )

    if sum(weights) <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one criterion weight must be greater than zero.",
        )

    criteria_types = request.criteria_types

    if criteria_types is None:
        criteria_types = ["benefit"] * criteria_count

    if len(criteria_types) != criteria_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Criteria types count must match criteria count.",
        )

    normalized_types = [
        str(item).strip().lower()
        for item in criteria_types
    ]

    if any(item not in {"benefit", "cost"} for item in normalized_types):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Criteria types must be 'benefit' or 'cost'.",
        )

    try:
        rankings = calculate_topsis(
            matrix,
            weights,
            normalized_types,
        )

        for item in rankings:
            index = item.get("alternative_index")

            if (
                isinstance(index, int)
                and 0 <= index < len(alternatives)
            ):
                item["alternative"] = alternatives[index]

        return success_response(
            "TOPSIS Decision Ranking",
            {
                "alternatives": alternatives,
                "criteria": criteria,
                "weights": weights,
                "criteria_types": normalized_types,
                "rankings": rankings,
                "result": rankings,
                "method": (
                    "Vector normalization, weighted normalized matrix, "
                    "ideal best/worst solutions and closeness coefficient"
                ),
            },
        )

    except Exception as exc:
        handle_service_error(exc, "TOPSIS calculation")


# ============================================================
# PERMISSION INFORMATION
# ============================================================

@router.get("/permissions")
def mathematical_lab_permissions(
    current_user=Depends(get_current_user),
):
    require_analysis_permission(current_user)

    admin = is_admin(current_user)
    station_officer = is_station_officer(current_user)
    chief = is_chief_officer(current_user)
    investigator = is_investigator(current_user)

    return success_response(
        "Mathematical Lab Permissions",
        {
            "role": get_role(current_user),

            "is_admin": admin,
            "is_station_officer": station_officer,
            "is_chief_officer": chief,
            "is_investigator": investigator,

            "can_run_analysis": True,

            "can_change_criteria": (
                station_officer or investigator
            ),

            "can_approve_allocation": (
                admin or station_officer
            ),

            "can_save_results": chief,
            "can_save_criteria": chief,

            "can_view_all_stations": admin,
            "can_view_own_station": station_officer,
            "can_view_assigned_records": investigator,
        },
    )