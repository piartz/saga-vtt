"""Generic exact geometry in fixed-point units (ADR 0004). No rule names live here.

Lengths are integers in ``q`` (0.1 mm); one inch is exactly 254 q. Distances between bases are
edge to edge. Every threshold compares squared integers, so there is no rounding.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

INCH = 254
Q_PER_MM = 10

Point = tuple[int, int]


@dataclass(frozen=True)
class Circle:
    x: int
    y: int
    r: int


def within(a: Circle, b: Circle, distance: int) -> bool:
    """Edge-to-edge distance between two round bases is at most ``distance``."""
    reach = distance + a.r + b.r
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 <= reach * reach


def fits_within(centre: Circle, figure: Circle, radius: int) -> bool:
    """``figure``'s whole base lies inside the circle of ``radius`` around ``centre``'s centre."""
    reach = radius - figure.r
    return reach >= 0 and (figure.x - centre.x) ** 2 + (figure.y - centre.y) ** 2 <= reach * reach


def overlaps(a: Circle, b: Circle) -> bool:
    """The bases share area (touching is allowed)."""
    reach = a.r + b.r
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 < reach * reach


def wholly_inside(c: Circle, x0: int, y0: int, x1: int, y1: int) -> bool:
    return x0 <= c.x - c.r and c.x + c.r <= x1 and y0 <= c.y - c.r and c.y + c.r <= y1


def point_segment_distance2(p: Point, a: Point, b: Point) -> Fraction:
    """Exact squared distance from ``p`` to the segment ``a``-``b`` (a point when a == b)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    px, py = p[0] - a[0], p[1] - a[1]
    if length2 == 0:
        return Fraction(px * px + py * py)
    t = Fraction(px * dx + py * dy, length2)
    t = min(Fraction(1), max(Fraction(0), t))
    ex, ey = px - t * dx, py - t * dy
    return ex * ex + ey * ey


def _orientation(a: Point, b: Point, c: Point) -> int:
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return (cross > 0) - (cross < 0)


def _on_segment(a: Point, b: Point, p: Point) -> bool:
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def segments_intersect(a1: Point, a2: Point, b1: Point, b2: Point) -> bool:
    """The closed segments share at least one point."""
    o1, o2 = _orientation(a1, a2, b1), _orientation(a1, a2, b2)
    o3, o4 = _orientation(b1, b2, a1), _orientation(b1, b2, a2)
    if o1 != o2 and o3 != o4:
        return True
    return (
        (o1 == 0 and _on_segment(a1, a2, b1))
        or (o2 == 0 and _on_segment(a1, a2, b2))
        or (o3 == 0 and _on_segment(b1, b2, a1))
        or (o4 == 0 and _on_segment(b1, b2, a2))
    )


def boxes_apart(a1: Point, a2: Point, b1: Point, b2: Point, margin: int) -> bool:
    """The segments' bounding boxes are more than ``margin`` apart on some axis, so the segments
    are too. A cheap integer test before an exact distance."""
    return (
        min(a1[0], a2[0]) - margin > max(b1[0], b2[0])
        or min(b1[0], b2[0]) - margin > max(a1[0], a2[0])
        or min(a1[1], a2[1]) - margin > max(b1[1], b2[1])
        or min(b1[1], b2[1]) - margin > max(a1[1], a2[1])
    )


def segment_distance2(a1: Point, a2: Point, b1: Point, b2: Point) -> Fraction:
    """Exact squared distance between two closed segments."""
    if segments_intersect(a1, a2, b1, b2):
        return Fraction(0)
    return min(
        point_segment_distance2(a1, b1, b2),
        point_segment_distance2(a2, b1, b2),
        point_segment_distance2(b1, a1, a2),
        point_segment_distance2(b2, a1, a2),
    )


def segment_overlaps(a: Point, b: Point, circle: Circle) -> bool:
    """The segment passes through the inside of the circle (grazing its edge does not count)."""
    return point_segment_distance2((circle.x, circle.y), a, b) < circle.r * circle.r


def strictly_inside(p: Point, circle: Circle) -> bool:
    return (p[0] - circle.x) ** 2 + (p[1] - circle.y) ** 2 < circle.r * circle.r


def crosses_twice(a: Point, b: Point, circle: Circle) -> bool:
    """The segment enters and leaves the circle: both ends outside, passing through it."""
    return (
        not strictly_inside(a, circle)
        and not strictly_inside(b, circle)
        and segment_overlaps(a, b, circle)
    )


def convex_hull(points: list[Point]) -> list[Point]:
    """Hull vertices in order (monotone chain); fewer than three points come back as given."""
    unique = sorted(set(points))
    if len(unique) < 3:
        return unique

    def cross(o: Point, a: Point, b: Point) -> int:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[Point] = []
    for p in unique:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[Point] = []
    for p in reversed(unique):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def segment_crosses_polygon(a: Point, b: Point, polygon: list[Point]) -> bool:
    """The segment touches the polygon's edges (a two-point polygon is a single segment)."""
    if len(polygon) < 2:
        return False
    edges = list(zip(polygon, polygon[1:] + polygon[:1], strict=True))
    if len(polygon) == 2:
        edges = edges[:1]
    return any(segments_intersect(a, b, p, q) for p, q in edges)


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
