
from collections import deque
from typing import Any, Dict, List, Set, Tuple


class Graph:
    """Undirected graph using an adjacency list."""

    def __init__(self):
        self.adjacency_list: Dict[Any, Set[Any]] = {}

    def add_node(self, node: Any) -> None:
        """Add a node if it does not already exist."""
        self.adjacency_list.setdefault(node, set())

    def add_edge(self, node_a: Any, node_b: Any) -> None:
        """Add an undirected edge."""
        self.add_node(node_a)
        self.add_node(node_b)

        if node_a == node_b:
            return

        self.adjacency_list[node_a].add(node_b)
        self.adjacency_list[node_b].add(node_a)

    def bfs(self, start_node: Any) -> List[Any]:
        """Breadth First Search."""
        if start_node not in self.adjacency_list:
            return []

        visited = {start_node}
        queue = deque([start_node])
        result = []

        while queue:
            current = queue.popleft()
            result.append(current)

            for neighbour in sorted(self.adjacency_list[current], key=str):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)

        return result

    def dfs(self, start_node: Any) -> List[Any]:
        """Iterative Depth First Search."""
        if start_node not in self.adjacency_list:
            return []

        visited = set()
        stack = [start_node]
        result = []

        while stack:
            current = stack.pop()

            if current in visited:
                continue

            visited.add(current)
            result.append(current)

            # Reverse sorting preserves ascending traversal order.
            neighbours = sorted(
                self.adjacency_list[current],
                key=str,
                reverse=True
            )

            for neighbour in neighbours:
                if neighbour not in visited:
                    stack.append(neighbour)

        return result

    def connected_components(self) -> List[List[Any]]:
        """Return all connected components."""
        visited = set()
        components = []

        for node in sorted(self.adjacency_list, key=str):
            if node in visited:
                continue

            component = self.bfs(node)
            visited.update(component)
            components.append(component)

        return components

    def articulation_points(self) -> List[Any]:
        """Find articulation points using Tarjan's algorithm."""
        visited = set()
        discovery = {}
        low = {}
        parent = {}
        points = set()
        timer = 0

        def visit(node):
            nonlocal timer

            visited.add(node)
            discovery[node] = timer
            low[node] = timer
            timer += 1

            children = 0

            for neighbour in sorted(
                self.adjacency_list[node],
                key=str
            ):
                if neighbour not in visited:
                    parent[neighbour] = node
                    children += 1

                    visit(neighbour)

                    low[node] = min(low[node], low[neighbour])

                    if node not in parent and children > 1:
                        points.add(node)

                    if (
                        node in parent
                        and low[neighbour] >= discovery[node]
                    ):
                        points.add(node)

                elif parent.get(node) != neighbour:
                    low[node] = min(
                        low[node],
                        discovery[neighbour]
                    )

        for node in sorted(self.adjacency_list, key=str):
            if node not in visited:
                visit(node)

        return sorted(points, key=str)

    def bridges(self) -> List[Tuple[Any, Any]]:
        """Find bridges using Tarjan's low-link algorithm."""
        visited = set()
        discovery = {}
        low = {}
        parent = {}
        result = []
        timer = 0

        def visit(node):
            nonlocal timer

            visited.add(node)
            discovery[node] = timer
            low[node] = timer
            timer += 1

            for neighbour in sorted(
                self.adjacency_list[node],
                key=str
            ):
                if neighbour not in visited:
                    parent[neighbour] = node
                    visit(neighbour)

                    low[node] = min(low[node], low[neighbour])

                    if low[neighbour] > discovery[node]:
                        result.append((node, neighbour))

                elif parent.get(node) != neighbour:
                    low[node] = min(
                        low[node],
                        discovery[neighbour]
                    )

        for node in sorted(self.adjacency_list, key=str):
            if node not in visited:
                visit(node)

        return sorted(
            result,
            key=lambda edge: (str(edge[0]), str(edge[1]))
        )

    def shortest_path(self, start_node: Any, end_node: Any) -> List[Any]:
        """Return the shortest unweighted path using BFS."""
        if (
            start_node not in self.adjacency_list
            or end_node not in self.adjacency_list
        ):
            return []

        queue = deque([start_node])
        parent = {start_node: None}

        while queue:
            current = queue.popleft()

            if current == end_node:
                path = []
                node = end_node

                while node is not None:
                    path.append(node)
                    node = parent[node]

                return list(reversed(path))

            for neighbour in sorted(
                self.adjacency_list[current],
                key=str
            ):
                if neighbour not in parent:
                    parent[neighbour] = current
                    queue.append(neighbour)

        return []

    def get_graph_data(self) -> Dict[str, Any]:
        """Return graph structure and counts."""
        nodes = sorted(self.adjacency_list, key=str)
        edges = []

        for node in nodes:
            for neighbour in sorted(
                self.adjacency_list[node],
                key=str
            ):
                if str(node) < str(neighbour):
                    edges.append({
                        "source": node,
                        "target": neighbour
                    })

        return {
            "nodes": nodes,
            "edges": edges,
            "total_nodes": len(nodes),
            "total_edges": len(edges)
        }
