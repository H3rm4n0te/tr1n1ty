"""Dependency graph helpers."""
from typing import Dict, List


def validate(deps: Dict[str, tuple]) -> None:
    """Raise ValueError for unknown dependencies, self-dependencies or cycles.

    `deps` maps job name -> tuple of dependency names (insertion order matters for messages only).
    """
    for name, ds in deps.items():
        for d in ds:
            if d == name:
                raise ValueError(f"job {name!r} depends on itself")
            if d not in deps:
                raise ValueError(f"job {name!r} depends on unknown job {d!r}")
    WHITE, GREY, BLACK = 0, 1, 2
    color = {n: WHITE for n in deps}
    for root in deps:
        if color[root] != WHITE:
            continue
        stack = [(root, iter(deps[root]))]
        path = [root]
        color[root] = GREY
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = BLACK
                stack.pop()
                path.pop()
            elif color[nxt] == GREY:
                cycle = path[path.index(nxt):] + [nxt]
                raise ValueError("dependency cycle: " + " -> ".join(cycle))
            elif color[nxt] == WHITE:
                color[nxt] = GREY
                stack.append((nxt, iter(deps[nxt])))
                path.append(nxt)


def topo_order(deps: Dict[str, tuple]) -> List[str]:
    """Dependencies before dependents; among jobs that are ready, insertion order is kept."""
    remaining = {n: len(ds) for n, ds in deps.items()}
    dependents = dependents_of(deps)
    order, ready = [], [n for n in deps if remaining[n] == 0]
    index = {n: i for i, n in enumerate(deps)}
    while ready:
        ready.sort(key=index.__getitem__)
        n = ready.pop(0)
        order.append(n)
        for d in dependents[n]:
            remaining[d] -= 1
            if remaining[d] == 0:
                ready.append(d)
    if len(order) != len(deps):
        raise ValueError("dependency cycle")
    return order


def dependents_of(deps: Dict[str, tuple]) -> Dict[str, List[str]]:
    out = {n: [] for n in deps}
    for n, ds in deps.items():
        for d in ds:
            out[d].append(n)
    return out


def descendants(deps: Dict[str, tuple], name: str) -> List[str]:
    """All jobs that depend on `name` directly or indirectly (breadth-first order)."""
    dependents = dependents_of(deps)
    seen, queue, out = {name}, [name], []
    while queue:
        cur = queue.pop(0)
        for d in dependents[cur]:
            if d not in seen:
                seen.add(d)
                out.append(d)
                queue.append(d)
    return out
