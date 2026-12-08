"""Generic exact geometry in fixed-point units (ADR 0004). No rule names live here.

Lengths are integers in ``q`` (0.1 mm); one inch is exactly 254 q. Distances between bases are
edge to edge. Every threshold compares squared integers, so there is no rounding.
"""

from __future__ import annotations

from dataclasses import dataclass

INCH = 254
Q_PER_MM = 10


@dataclass(frozen=True)
class Circle:
    x: int
    y: int
    r: int


def within(a: Circle, b: Circle, distance: int) -> bool:
    """Edge-to-edge distance between two round bases is at most ``distance``."""
    reach = distance + a.r + b.r
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 <= reach * reach


def overlaps(a: Circle, b: Circle) -> bool:
    """The bases share area (touching is allowed)."""
    reach = a.r + b.r
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 < reach * reach


def wholly_inside(c: Circle, x0: int, y0: int, x1: int, y1: int) -> bool:
    return x0 <= c.x - c.r and c.x + c.r <= x1 and y0 <= c.y - c.r and c.y + c.r <= y1


def connected(circles: list[Circle], distance: int) -> bool:
    """Every base is linked to every other through chains of bases within ``distance``."""
    if not circles:
        return True
    reached = {0}
    frontier = [0]
    while frontier:
        i = frontier.pop()
        for j, other in enumerate(circles):
            if j not in reached and within(circles[i], other, distance):
                reached.add(j)
                frontier.append(j)
    return len(reached) == len(circles)
