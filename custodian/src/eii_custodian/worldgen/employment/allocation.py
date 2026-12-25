"""Exact proportional tables and integral residual flow (SYN-74, F16)."""

from fractions import Fraction

from eii_custodian.worldgen.employment.inputs import WorldRefusal


def controlled_round(
    matrix: tuple[tuple[Fraction, ...], ...],
    row_totals: tuple[int, ...],
    column_totals: tuple[int, ...],
    *,
    steps: dict[str, int] | None = None,
) -> tuple[tuple[int, ...], ...]:
    """Floor then integral unit-edge Dinic flow; deterministic, iterative paths."""
    if len(matrix) != len(row_totals) or any(
        len(r) != len(column_totals) for r in matrix
    ):
        raise WorldRefusal("allocation_shape")
    if any(type(n) is not int or n < 0 for n in (*row_totals, *column_totals)) or sum(
        row_totals
    ) != sum(column_totals):
        raise WorldRefusal("infeasible_capacities")
    if any(not isinstance(v, Fraction) or v < 0 for r in matrix for v in r):
        raise WorldRefusal("allocation_fraction")
    floors = [list(v.numerator // v.denominator for v in row) for row in matrix]
    row_left = [n - sum(r) for n, r in zip(row_totals, floors, strict=True)]
    col_left = [n - sum(r[j] for r in floors) for j, n in enumerate(column_totals)]
    if any(n < 0 for n in (*row_left, *col_left)):
        raise WorldRefusal("infeasible_capacities")
    source = len(row_totals) + len(column_totals)
    sink = source + 1
    graph: list[list[list[int]]] = [[] for _ in range(sink + 1)]
    operations = 0

    def edge(a: int, b: int, capacity: int) -> list[int]:
        forward = [b, len(graph[b]), capacity]
        reverse = [a, len(graph[a]), 0]
        graph[a].append(forward)
        graph[b].append(reverse)
        return forward

    residuals = []
    for i, row in enumerate(matrix):
        edge(source, i, row_left[i])
        order = sorted(
            (j for j, v in enumerate(row) if v.denominator != 1),
            key=lambda j: (-(row[j] - floors[i][j]), j),
        )
        for j in order:
            residuals.append((i, j, edge(i, len(row_totals) + j, 1)))
    for j, n in enumerate(col_left):
        edge(len(row_totals) + j, sink, n)
    remaining = sum(row_left)
    while remaining:
        level = [-1] * len(graph)
        level[source] = 0
        queue = [source]
        for node in queue:
            for following, _reverse, capacity in graph[node]:
                operations += 1
                if capacity and level[following] < 0:
                    level[following] = level[node] + 1
                    queue.append(following)
        if level[sink] < 0:
            raise WorldRefusal("infeasible_capacities")
        cursor = [0] * len(graph)
        path: list[tuple[int, int]] = []
        node = source
        while True:
            if node == sink:
                amount = min(graph[a][b][-1] for a, b in path)
                for a, b in path:
                    target, reverse, _ = graph[a][b]
                    graph[a][b][-1] -= amount
                    graph[target][reverse][-1] += amount
                remaining -= amount
                path = []
                node = source
                continue
            while cursor[node] < len(graph[node]):
                following, _reverse, capacity = graph[node][cursor[node]]
                operations += 1
                if capacity and level[following] == level[node] + 1:
                    break
                cursor[node] += 1
            if cursor[node] == len(graph[node]):
                if not path:
                    break
                node, _ = path.pop()
                cursor[node] += 1
            else:
                path.append((node, cursor[node]))
                node = graph[node][cursor[node]][0]
    for i, j, link in residuals:
        floors[i][j] += 1 - link[-1]
    if steps is not None:
        steps["round"] = steps.get("round", 0) + operations
    return tuple(tuple(row) for row in floors)
