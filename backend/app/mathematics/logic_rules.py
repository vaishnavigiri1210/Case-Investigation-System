
from typing import Optional


HIGH_SIMILARITY_THRESHOLD = 0.70
MEDIUM_SIMILARITY_THRESHOLD = 0.40
MINIMUM_AVAILABLE_WEIGHT = 0.40


def is_high_similarity(score: Optional[float]) -> bool:
    """Check whether similarity is 70% or higher."""
    return score is not None and score >= HIGH_SIMILARITY_THRESHOLD


def is_medium_similarity(score: Optional[float]) -> bool:
    """Check whether similarity is between 40% and 70%."""
    return (
        score is not None
        and MEDIUM_SIMILARITY_THRESHOLD <= score < HIGH_SIMILARITY_THRESHOLD
    )


def has_sufficient_data(available_weight: Optional[float]) -> bool:
    """Check whether enough attribute information is available."""
    return (
        available_weight is not None
        and available_weight >= MINIMUM_AVAILABLE_WEIGHT
    )


def evaluate_case_link_rules(
    weighted_result: dict,
    ml_score: Optional[float] = None,
) -> dict:
    """
    Apply explainable logical rules to FIR similarity results.

    ML score is displayed separately and does not override
    the deterministic mathematical score.

    Output is a review recommendation, not a guilt prediction.
    """

    math_score = weighted_result.get("weighted_score")
    available_weight = weighted_result.get("available_weight", 0)

    missing_attributes = weighted_result.get(
        "missing_attributes", []
    )

    reasons = []
    triggered_rules = []

    # Rule 1: Check whether sufficient information is available.
    if not has_sufficient_data(available_weight):
        triggered_rules.append("INSUFFICIENT_DATA")
        reasons.append(
            "Insufficient attribute information for reliable comparison."
        )

        recommendation = "INSUFFICIENT_DATA"

    # Rule 2: High mathematical similarity.
    elif is_high_similarity(math_score):
        triggered_rules.append("HIGH_SIMILARITY")
        reasons.append(
            "Mathematical similarity is 70% or higher. "
            "Prioritize the pair for human review."
        )

        recommendation = "HIGH_PRIORITY_REVIEW"

    # Rule 3: Medium mathematical similarity.
    elif is_medium_similarity(math_score):
        triggered_rules.append("MEDIUM_SIMILARITY")
        reasons.append(
            "Mathematical similarity is between 40% and 70%. "
            "Manual investigation is recommended."
        )

        recommendation = "MANUAL_REVIEW"

    # Rule 4: Low mathematical similarity.
    else:
        triggered_rules.append("LOW_SIMILARITY")
        reasons.append(
            "Mathematical similarity is below 40%. "
            "Low-priority review may be appropriate."
        )

        recommendation = "LOW_PRIORITY_REVIEW"

    # Rule 5: Identify missing information.
    if missing_attributes:
        triggered_rules.append("MISSING_INFORMATION")
        reasons.append(
            "Some attributes are missing and require verification."
        )

    # Validate and report ML score separately.
    if ml_score is not None:
        if not 0.0 <= ml_score <= 1.0:
            raise ValueError("ML score must be between 0 and 1.")

    return {
        "recommendation": recommendation,
        "math_score": math_score,
        "ml_score": ml_score,
        "triggered_rules": triggered_rules,
        "missing_attributes": missing_attributes,
        "reasons": reasons,
        "is_guilt_determination": False,
        "requires_human_review": True,
    }
