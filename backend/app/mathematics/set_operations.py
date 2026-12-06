
from typing import Any, Iterable


def _normalize(values: Iterable[Any] | None) -> set:
    """
    Convert input values into a set.
    Handles None and removes duplicate values.
    """
    if values is None:
        return set()

    return {
        value.strip().lower() if isinstance(value, str) else value
        for value in values
        if value is not None and value != ""
    }


def intersection(set_a: Iterable[Any], set_b: Iterable[Any]) -> set:
    """
    Return common elements present in both sets.
    """
    a = _normalize(set_a)
    b = _normalize(set_b)

    return a.intersection(b)


def union(set_a: Iterable[Any], set_b: Iterable[Any]) -> set:
    """
    Return all unique elements from both sets.
    """
    a = _normalize(set_a)
    b = _normalize(set_b)

    return a.union(b)


def difference(set_a: Iterable[Any], set_b: Iterable[Any]) -> set:
    """
    Return elements present in set A but not in set B.
    """
    a = _normalize(set_a)
    b = _normalize(set_b)

    return a.difference(b)


def symmetric_difference(
    set_a: Iterable[Any],
    set_b: Iterable[Any]
) -> set:
    """
    Return elements present in either set, but not in both.
    """
    a = _normalize(set_a)
    b = _normalize(set_b)

    return a.symmetric_difference(b)


def compare_sets(
    set_a: Iterable[Any],
    set_b: Iterable[Any]
) -> dict:
    """
    Perform all major set operations and return
    a structured comparison result.
    """
    a = _normalize(set_a)
    b = _normalize(set_b)

    common = a.intersection(b)
    all_elements = a.union(b)

    return {
        "set_a": sorted(a, key=str),
        "set_b": sorted(b, key=str),
        "intersection": sorted(common, key=str),
        "union": sorted(all_elements, key=str),
        "a_minus_b": sorted(a - b, key=str),
        "b_minus_a": sorted(b - a, key=str),
        "symmetric_difference": sorted(
            a.symmetric_difference(b),
            key=str
        ),
        "common_count": len(common),
        "total_unique_count": len(all_elements),
    }
