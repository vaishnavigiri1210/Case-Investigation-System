
"""Advanced Discrete Mathematics Engine.

Core algorithms for the Police Case Intelligence System.

Mathematical results are analytical outputs only. They must not be
interpreted as proof of guilt, intent, or criminal involvement.
"""

from collections import deque
from itertools import combinations
from math import comb, perm
import ast
import re
from typing import Any


# =========================================================
# COMMON VALIDATION
# =========================================================

MAX_COMBINATORICS_N = 1000
MAX_TRUTH_TABLE_VARIABLES = 12
MAX_SEQUENCE_TERMS = 10000


def _unique_sorted(values):
    """Return deterministic unique values."""
    return sorted(set(values), key=lambda value: str(value).lower())


def _validate_list(value, name):
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple, set)):
        raise ValueError(f"{name} must be a list of values.")

    return list(value)


# =========================================================
# 1. SET THEORY
# =========================================================

def set_operations(set_a, set_b):
    """Union, intersection, differences, symmetric difference and Jaccard."""

    a_values = _validate_list(set_a, "set_a")
    b_values = _validate_list(set_b, "set_b")

    try:
        a = set(a_values)
        b = set(b_values)
    except TypeError:
        raise ValueError("Set elements must be hashable values.")

    union = a | b
    intersection = a & b

    # Convention: similarity of two empty sets is 1.
    jaccard = (
        len(intersection) / len(union)
        if union
        else 1.0
    )

    return {
        "set_a": _unique_sorted(a),
        "set_b": _unique_sorted(b),
        "union": _unique_sorted(union),
        "intersection": _unique_sorted(intersection),
        "difference_a_b": _unique_sorted(a - b),
        "difference_b_a": _unique_sorted(b - a),
        "symmetric_difference": _unique_sorted(a ^ b),

        "cardinality_a": len(a),
        "cardinality_b": len(b),
        "union_cardinality": len(union),
        "intersection_cardinality": len(intersection),

        "jaccard_similarity": round(jaccard, 6),
        "jaccard_percentage": round(jaccard * 100, 2),

        "formula": (
            "|A ∩ B| / |A ∪ B|; "
            "when both sets are empty, similarity is defined as 1."
        ),
    }


def jaccard_similarity(set_a, set_b):
    """Return Jaccard similarity between two collections."""
    result = set_operations(set_a, set_b)
    return result["jaccard_similarity"]


# =========================================================
# 2. WEIGHTED SIMILARITY SCORING
# =========================================================

def weighted_similarity_score(
    comparisons: dict,
    weights: dict,
    missing_values=None,
    conflicting_values=None,
):
    """
    Calculate an explainable weighted score.

    comparisons example:
        {
            "vehicle": 1,
            "location": 0.8,
            "time": 0.5
        }

    weights example:
        {
            "vehicle": 0.4,
            "location": 0.35,
            "time": 0.25
        }

    Only valid, available comparisons are included in the denominator.
    Missing/conflicting values are not silently treated as mismatches.
    """

    if not isinstance(comparisons, dict):
        raise ValueError("comparisons must be a dictionary.")

    if not isinstance(weights, dict):
        raise ValueError("weights must be a dictionary.")

    missing_values = set(missing_values or [])
    conflicting_values = set(conflicting_values or [])

    numerator = 0.0
    denominator = 0.0
    included = []
    excluded = []

    for attribute, raw_weight in weights.items():

        try:
            weight = float(raw_weight)
        except (TypeError, ValueError):
            raise ValueError(
                f"Invalid weight for attribute '{attribute}'."
            )

        if weight < 0:
            raise ValueError("Weights cannot be negative.")

        if weight == 0:
            excluded.append({
                "attribute": attribute,
                "reason": "ZERO_WEIGHT",
            })
            continue

        if attribute in missing_values:
            excluded.append({
                "attribute": attribute,
                "reason": "MISSING_VALUE",
            })
            continue

        if attribute in conflicting_values:
            excluded.append({
                "attribute": attribute,
                "reason": "CONFLICTING_VALUE",
            })
            continue

        if attribute not in comparisons:
            excluded.append({
                "attribute": attribute,
                "reason": "NOT_COMPARED",
            })
            continue

        try:
            score = float(comparisons[attribute])
        except (TypeError, ValueError):
            excluded.append({
                "attribute": attribute,
                "reason": "INVALID_SCORE",
            })
            continue

        if not 0 <= score <= 1:
            raise ValueError(
                f"Score for '{attribute}' must be between 0 and 1."
            )

        numerator += weight * score
        denominator += weight

        included.append({
            "attribute": attribute,
            "score": round(score, 6),
            "weight": round(weight, 6),
            "weighted_contribution": round(
                weight * score,
                6,
            ),
        })

    final_score = (
        numerator / denominator
        if denominator > 0
        else None
    )

    return {
        "weighted_score": (
            round(final_score, 6)
            if final_score is not None
            else None
        ),
        "weighted_percentage": (
            round(final_score * 100, 2)
            if final_score is not None
            else None
        ),
        "numerator": round(numerator, 6),
        "denominator": round(denominator, 6),
        "included_attributes": included,
        "excluded_attributes": excluded,
        "formula": "Σ(weight × score) / Σ(included weights)",
        "human_review_required": True,
        "interpretation": (
            "Analytical similarity score only. "
            "It does not establish identity, guilt, or a confirmed link."
        ),
    }


# =========================================================
# 3. RELATION PROPERTIES
# =========================================================

def analyze_relation(elements, pairs):
    universe_values = _validate_list(elements, "elements")
    pair_values = _validate_list(pairs, "pairs")

    try:
        universe = set(universe_values)
    except TypeError:
        raise ValueError("Universe elements must be hashable.")

    relation = set()

    for pair in pair_values:

        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(
                "Every relation pair must contain exactly two elements."
            )

        a, b = pair

        if a not in universe or b not in universe:
            raise ValueError(
                "Relation contains an element outside the given set."
            )

        relation.add((a, b))

    reflexive = all(
        (element, element) in relation
        for element in universe
    )

    symmetric = all(
        (b, a) in relation
        for a, b in relation
    )

    antisymmetric = all(
        a == b or (b, a) not in relation
        for a, b in relation
    )

    transitive = True

    adjacency = {}

    for a, b in relation:
        adjacency.setdefault(a, set()).add(b)

    for a, b in relation:
        for c in adjacency.get(b, set()):
            if (a, c) not in relation:
                transitive = False
                break

        if not transitive:
            break

    equivalence = (
        reflexive
        and symmetric
        and transitive
    )

    partial_order = (
        reflexive
        and antisymmetric
        and transitive
    )

    classes = (
        equivalence_classes(universe, relation)
        if equivalence
        else []
    )

    return {
        "reflexive": reflexive,
        "symmetric": symmetric,
        "antisymmetric": antisymmetric,
        "transitive": transitive,

        "equivalence_relation": equivalence,
        "partial_order_relation": partial_order,

        "relation_size": len(relation),
        "universe_size": len(universe),

        "equivalence_classes": classes,

        "relation_pairs": [
            [a, b]
            for a, b in sorted(
                relation,
                key=lambda pair: (
                    str(pair[0]),
                    str(pair[1]),
                ),
            )
        ],
    }


def equivalence_classes(universe, relation):
    """Compute equivalence classes for a valid equivalence relation."""
    remaining = set(universe)
    classes = []

    adjacency = {}

    for a, b in relation:
        adjacency.setdefault(a, set()).add(b)

    while remaining:

        element = min(remaining, key=str)

        group = set(adjacency.get(element, set()))
        group.add(element)

        classes.append(
            _unique_sorted(group)
        )

        remaining -= group

    return classes


# =========================================================
# 4. COMBINATORICS
# =========================================================

def combinations_count(n, r):
    if not isinstance(n, int) or not isinstance(r, int):
        raise ValueError("n and r must be integers.")

    if n < 0 or r < 0:
        raise ValueError("n and r must be non-negative.")

    if n > MAX_COMBINATORICS_N:
        raise ValueError(
            f"n cannot exceed {MAX_COMBINATORICS_N}."
        )

    if r > n:
        return 0

    return comb(n, r)


def permutations_count(n, r):
    if not isinstance(n, int) or not isinstance(r, int):
        raise ValueError("n and r must be integers.")

    if n < 0 or r < 0:
        raise ValueError("n and r must be non-negative.")

    if n > MAX_COMBINATORICS_N:
        raise ValueError(
            f"n cannot exceed {MAX_COMBINATORICS_N}."
        )

    if r > n:
        return 0

    return perm(n, r)


def analyze_combinatorics(n, r):
    ncr = combinations_count(n, r)
    npr = permutations_count(n, r)

    return {
        "n": n,
        "r": r,
        "nCr": ncr,
        "nPr": npr,

        "formulas": {
            "combination": "n! / (r! × (n-r)!)",
            "permutation": "n! / (n-r)!",
        },

        "explanation": {
            "combination": (
                "Selection where order does not matter."
            ),
            "permutation": (
                "Arrangement where order matters."
            ),
        },
    }


# =========================================================
# 5. GRAPH THEORY
# =========================================================

def build_adjacency(nodes, edges, directed=False):
    node_values = _validate_list(nodes, "nodes")
    edge_values = _validate_list(edges, "edges")

    graph = {}

    for node in node_values:
        try:
            graph[node] = set()
        except TypeError:
            raise ValueError("Graph nodes must be hashable.")

    if len(graph) != len(node_values):
        raise ValueError("Graph contains duplicate nodes.")

    for edge in edge_values:

        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            raise ValueError(
                "Every graph edge must contain exactly two nodes."
            )

        source, target = edge

        if source not in graph or target not in graph:
            raise ValueError(
                "Graph edge refers to an unknown node."
            )

        graph[source].add(target)

        if not directed:
            graph[target].add(source)

    return graph


def graph_bfs(graph, start):
    if start not in graph:
        raise ValueError("Starting node does not exist.")

    visited = {start}
    queue = deque([start])
    order = []

    while queue:
        node = queue.popleft()
        order.append(node)

        for neighbour in sorted(graph[node], key=str):
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append(neighbour)

    return order


def graph_dfs(graph, start):
    if start not in graph:
        raise ValueError("Starting node does not exist.")

    visited = set()
    order = []
    stack = [start]

    while stack:
        node = stack.pop()

        if node in visited:
            continue

        visited.add(node)
        order.append(node)

        neighbours = sorted(
            graph[node],
            key=str,
            reverse=True,
        )

        for neighbour in neighbours:
            if neighbour not in visited:
                stack.append(neighbour)

    return order


def connected_components(graph):
    """Connected components of an undirected graph."""
    visited = set()
    components = []

    for node in sorted(graph, key=str):

        if node in visited:
            continue

        component = []
        queue = deque([node])
        visited.add(node)

        while queue:
            current = queue.popleft()
            component.append(current)

            for neighbour in sorted(
                graph[current],
                key=str,
            ):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)

        components.append(
            sorted(component, key=str)
        )

    return components


def shortest_path(graph, start, target):
    if start not in graph or target not in graph:
        raise ValueError(
            "Start or target node does not exist."
        )

    queue = deque([start])
    parent = {start: None}

    while queue:
        current = queue.popleft()

        if current == target:
            break

        for neighbour in sorted(
            graph[current],
            key=str,
        ):
            if neighbour not in parent:
                parent[neighbour] = current
                queue.append(neighbour)

    if target not in parent:
        return {
            "found": False,
            "path": [],
            "distance": None,
        }

    path = []
    current = target

    while current is not None:
        path.append(current)
        current = parent[current]

    path.reverse()

    return {
        "found": True,
        "path": path,
        "distance": len(path) - 1,
    }


def _articulation_points_and_bridges(graph):
    """Tarjan DFS algorithm for an undirected graph."""
    discovery = {}
    low = {}
    parent = {}

    articulation = set()
    bridges = []

    time = 0

    def dfs(node):
        nonlocal time

        discovery[node] = time
        low[node] = time
        time += 1

        children = 0

        for neighbour in sorted(graph[node], key=str):

            if neighbour not in discovery:
                parent[neighbour] = node
                children += 1

                dfs(neighbour)

                low[node] = min(
                    low[node],
                    low[neighbour],
                )

                if node not in parent and children > 1:
                    articulation.add(node)

                if (
                    node in parent
                    and low[neighbour] >= discovery[node]
                ):
                    articulation.add(node)

                if low[neighbour] > discovery[node]:
                    bridges.append(
                        sorted(
                            [node, neighbour],
                            key=str,
                        )
                    )

            elif parent.get(node) != neighbour:
                low[node] = min(
                    low[node],
                    discovery[neighbour],
                )

    for node in sorted(graph, key=str):
        if node not in discovery:
            dfs(node)

    bridges.sort(
        key=lambda edge: (
            str(edge[0]),
            str(edge[1]),
        )
    )

    return (
        sorted(articulation, key=str),
        bridges,
    )


def analyze_graph(
    nodes,
    edges,
    start=None,
    target=None,
    directed=False,
):
    graph = build_adjacency(
        nodes,
        edges,
        directed,
    )

    edge_count = (
        sum(len(neighbours) for neighbours in graph.values())
        if directed
        else sum(len(neighbours) for neighbours in graph.values()) // 2
    )

    # Weak components for directed graphs.
    if directed:
        weak_graph = {
            node: set(neighbours)
            for node, neighbours in graph.items()
        }

        for source, neighbours in graph.items():
            for target_node in neighbours:
                weak_graph[target_node].add(source)

        components = connected_components(weak_graph)
        articulation = []
        bridges = []

    else:
        components = connected_components(graph)

        articulation, bridges = (
            _articulation_points_and_bridges(graph)
        )

    result = {
        "node_count": len(graph),
        "edge_count": edge_count,
        "directed": directed,

        "connected_components": components,
        "component_count": len(components),

        "articulation_points": articulation,
        "bridges": bridges,
    }

    if start is not None:
        result["bfs"] = graph_bfs(graph, start)
        result["dfs"] = graph_dfs(graph, start)

    if start is not None and target is not None:
        result["shortest_path"] = shortest_path(
            graph,
            start,
            target,
        )

    return result


# =========================================================
# 6. RECURRENCE RELATIONS
# =========================================================

def fibonacci_sequence(count):
    if not isinstance(count, int):
        raise ValueError("Count must be an integer.")

    if count < 0 or count > MAX_SEQUENCE_TERMS:
        raise ValueError(
            f"Count must be between 0 and {MAX_SEQUENCE_TERMS}."
        )

    sequence = []
    a, b = 0, 1

    for _ in range(count):
        sequence.append(a)
        a, b = b, a + b

    return sequence


def linear_recurrence(initial_values, coefficients, count):
    """
    Generate a linear recurrence.

    Coefficients are ordered newest-to-oldest.

    Example:
        initial_values = [0, 1]
        coefficients = [1, 1]

        a(n) = 1*a(n-1) + 1*a(n-2)
    """

    initial_values = _validate_list(
        initial_values,
        "initial_values",
    )

    coefficients = _validate_list(
        coefficients,
        "coefficients",
    )

    if not initial_values:
        raise ValueError("Initial values are required.")

    if not coefficients:
        raise ValueError("Coefficients are required.")

    if len(initial_values) != len(coefficients):
        raise ValueError(
            "Number of initial values must equal recurrence order."
        )

    if not isinstance(count, int):
        raise ValueError("Count must be an integer.")

    if count < 0 or count > MAX_SEQUENCE_TERMS:
        raise ValueError(
            f"Count must be between 0 and {MAX_SEQUENCE_TERMS}."
        )

    try:
        sequence = [
            float(value) if isinstance(value, float) else int(value)
            for value in initial_values[:count]
        ]

        coefficient_values = [
            float(value) if isinstance(value, float) else int(value)
            for value in coefficients
        ]

    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            "Initial values and coefficients must be numeric."
        )

    order = len(coefficient_values)

    while len(sequence) < count:

        next_value = 0

        for index, coefficient in enumerate(
            coefficient_values
        ):
            next_value += (
                coefficient
                * sequence[-1 - index]
            )

        sequence.append(next_value)

    return sequence


# =========================================================
# 7. PROPOSITIONAL LOGIC
# =========================================================

def truth_table(expression, variables):
    """
    Safe Boolean expression evaluator.

    Supported:
        A and B
        A or B
        not A
        A == B
        A != B
        A ^ B

    No eval() or arbitrary Python execution is used.
    """

    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("Logical expression is required.")

    variables = _validate_list(variables, "variables")

    if len(variables) > MAX_TRUTH_TABLE_VARIABLES:
        raise ValueError(
            f"Maximum {MAX_TRUTH_TABLE_VARIABLES} variables are allowed."
        )

    if any(
        not isinstance(variable, str)
        or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable)
        for variable in variables
    ):
        raise ValueError(
            "Variables must be valid identifiers such as A, B or P1."
        )

    if len(set(variables)) != len(variables):
        raise ValueError("Duplicate variables are not allowed.")

    allowed_names = set(variables)

    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        raise ValueError("Invalid logical expression.")

    def validate(node):

        if isinstance(node, ast.Expression):
            validate(node.body)

        elif isinstance(node, ast.Name):
            if node.id not in allowed_names:
                raise ValueError(
                    f"Unknown variable: {node.id}"
                )

        elif isinstance(node, ast.Constant):
            if not isinstance(node.value, bool):
                raise ValueError(
                    "Only Boolean constants True and False are allowed."
                )

        elif isinstance(node, ast.BoolOp):
            if not isinstance(node.op, (ast.And, ast.Or)):
                raise ValueError("Unsupported logical operator.")

            if len(node.values) < 2:
                raise ValueError("Logical operation needs two operands.")

            for value in node.values:
                validate(value)

        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, ast.Not):
                raise ValueError("Only NOT is supported.")

            validate(node.operand)

        elif isinstance(node, ast.Compare):
            if (
                len(node.ops) != 1
                or not isinstance(
                    node.ops[0],
                    (ast.Eq, ast.NotEq),
                )
                or len(node.comparators) != 1
            ):
                raise ValueError(
                    "Only Boolean equality and inequality are supported."
                )

            validate(node.left)
            validate(node.comparators[0])

        elif isinstance(node, ast.BinOp):
            if not isinstance(node.op, ast.BitXor):
                raise ValueError("Only XOR is supported for binary operations.")

            validate(node.left)
            validate(node.right)

        else:
            raise ValueError(
                "Unsupported logical expression."
            )

    validate(tree)

    def evaluate(node, values):

        if isinstance(node, ast.Expression):
            return evaluate(node.body, values)

        if isinstance(node, ast.Name):
            return values[node.id]

        if isinstance(node, ast.Constant):
            return node.value

        if isinstance(node, ast.UnaryOp):
            return not evaluate(node.operand, values)

        if isinstance(node, ast.BoolOp):

            evaluated = [
                evaluate(item, values)
                for item in node.values
            ]

            if isinstance(node.op, ast.And):
                return all(evaluated)

            return any(evaluated)

        if isinstance(node, ast.Compare):
            left = evaluate(node.left, values)
            right = evaluate(node.comparators[0], values)

            if isinstance(node.ops[0], ast.Eq):
                return left == right

            return left != right

        if isinstance(node, ast.BinOp):
            return (
                evaluate(node.left, values)
                != evaluate(node.right, values)
            )

        raise ValueError("Unsupported expression.")

    rows = []

    for combination in range(2 ** len(variables)):

        values = {
            variable: bool(
                combination & (1 << index)
            )
            for index, variable in enumerate(variables)
        }

        rows.append({
            "values": values,
            "result": bool(
                evaluate(tree, values)
            ),
        })

    outcomes = [
        row["result"]
        for row in rows
    ]

    if all(outcomes):
        classification = "TAUTOLOGY"

    elif not any(outcomes):
        classification = "CONTRADICTION"

    else:
        classification = "CONTINGENCY"

    return {
        "expression": expression,
        "variables": variables,
        "rows": rows,
        "classification": classification,
        "true_count": sum(outcomes),
        "false_count": len(outcomes) - sum(outcomes),
        "total_combinations": len(rows),
    }
