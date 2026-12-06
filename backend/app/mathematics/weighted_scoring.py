
from typing import Optional


DEFAULT_WEIGHTS = {
    "persons": 0.30,
    "vehicles": 0.25,
    "evidence": 0.20,
    "incident_locations": 0.15,
    "modus_operandi": 0.10,
}


def calculate_weighted_score(
    similarities: dict,
    weights: Optional[dict] = None,
) -> dict:
    """
    Calculate weighted FIR similarity score.

    Formula:
    Score = Sum(weight * similarity) / Sum(available weights)

    Missing attributes (None) are excluded.
    They are not treated as mismatches.
    """

    if weights is None:
        weights = DEFAULT_WEIGHTS

    weighted_total = 0.0
    available_weight = 0.0

    attribute_scores = {}
    missing_attributes = []

    for attribute, weight in weights.items():

        if weight < 0:
            raise ValueError(
                f"Weight cannot be negative: {attribute}"
            )

        similarity = similarities.get(attribute)

        if similarity is None:
            missing_attributes.append(attribute)
            continue

        if not 0.0 <= similarity <= 1.0:
            raise ValueError(
                f"Similarity for {attribute} must be between 0 and 1."
            )

        weighted_total += similarity * weight
        available_weight += weight

        attribute_scores[attribute] = {
            "similarity": round(similarity, 4),
            "weight": weight,
            "weighted_value": round(similarity * weight, 4),
        }

    if available_weight == 0:
        return {
            "weighted_score": None,
            "available_weight": 0,
            "attribute_scores": attribute_scores,
            "missing_attributes": missing_attributes,
            "message": "Insufficient information to calculate a score.",
        }

    final_score = weighted_total / available_weight

    return {
        "weighted_score": round(final_score, 4),
        "available_weight": round(available_weight, 4),
        "attribute_scores": attribute_scores,
        "missing_attributes": missing_attributes,
        "message": "Score calculated using available attributes only.",
    }
