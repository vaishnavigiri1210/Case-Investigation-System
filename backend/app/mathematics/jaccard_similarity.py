
from typing import Any, Iterable

from backend.app.mathematics.set_operations import (
    intersection,
    union,
)


def jaccard_similarity(
    set_a: Iterable[Any] | None,
    set_b: Iterable[Any] | None,
) -> float | None:
    """
    Calculate Jaccard Similarity.

    Formula:
        J(A, B) = |A intersection B| / |A union B|

    Returns:
        Float between 0 and 1.
        None when both sets are empty because
        similarity cannot be meaningfully determined.
    """

    common_elements = intersection(set_a or [], set_b or [])
    all_elements = union(set_a or [], set_b or [])

    if not all_elements:
        return None

    return round(len(common_elements) / len(all_elements), 4)


def compare_fir_attributes(
    fir_1: dict,
    fir_2: dict,
) -> dict:
    """
    Compare multiple FIR attributes independently.
    """

    attributes = [
        "persons",
        "vehicles",
        "evidence",
        "incident_locations",
        "modus_operandi",
    ]

    results = {}

    for attribute in attributes:
        values_1 = fir_1.get(attribute)
        values_2 = fir_2.get(attribute)

        # Missing information is not treated as a mismatch.
        if values_1 is None or values_2 is None:
            results[attribute] = None
            continue

        results[attribute] = jaccard_similarity(
            values_1,
            values_2,
        )

    return results
