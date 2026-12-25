"""Movement for move activations and manoeuvres (MVP M3; R04, R14).

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- Terrain (M4): a unit with any figure in uneven or dangerous terrain at any point of the move,
  starting, crossing, or ending, moves at most S (pp.18, 35); otherwise M, or L when mounted.
  A manoeuvre must start in and stay in open terrain.
- Each figure moves along one straight ruler. The optional M+M bend of an L move is not offered.
- The unit's own figures are checked at their final positions only. A final formation that passes
  both cohesion checks always has a legal move order (its reference figure first, then outward
  through VS links), so clients do not submit one.
- Round bases only.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.geometry import (
    Circle,
    boxes_apart,
    overlaps,
    point_segment_distance2,
    segment_distance2,
    wholly_inside,
    within,
)
from app.protocol_generated import SagaTerrainPiece, SagaUnit
from app.rules.packs.models import Pack
from app.rules.saga.deployment import BANDS, TABLE_DEPTH, TABLE_WIDTH, formation_problem
from app.rules.saga.terrain import difficult, path_touches, touches


@dataclass(frozen=True)
class Obstacle:
    """Another unit on the table, as seen by a moving unit."""

    figures: tuple[Circle, ...]
    enemy: bool
    mounted: bool


def circles(unit: SagaUnit) -> list[Circle]:
    return [Circle(f["x_q"], f["y_q"], f["radius_q"]) for f in unit["figures"]]


def obstacles(pack: Pack, units: tuple[SagaUnit, ...], unit: SagaUnit) -> list[Obstacle]:
    """Every other unit on the table, from ``unit``'s point of view."""
    loadouts = {item.id: item for item in pack.loadouts}
    return [
        Obstacle(
            tuple(circles(other)),
            other["seat_id"] != unit["seat_id"],
            "horse" in loadouts[other["loadout_id"]].equipment_ids,
        )
        for other in units
        if other["id"] != unit["id"]
    ]


def move_allowance(mounted: bool) -> tuple[int, str]:
    return (BANDS["L"], "L") if mounted else (BANDS["M"], "M")


def gap_pairs(unit: Obstacle) -> list[tuple[Circle, Circle]]:
    """Pairs of the unit's figures whose gap is impassable: at most S apart, or M when mounted."""
    gap = BANDS["M"] if unit.mounted else BANDS["S"]
    return [
        (a, b)
        for index, a in enumerate(unit.figures)
        for b in unit.figures[index + 1 :]
        if within(a, b, gap)
    ]


def in_gap(figure: Circle, a: Circle, b: Circle) -> bool:
    """``figure`` overlaps the space spanned by the two bases ``a`` and ``b`` of one unit."""
    reach = figure.r + a.r
    return point_segment_distance2((figure.x, figure.y), (a.x, a.y), (b.x, b.y)) < reach * reach


def gap_problem(figures: list[Circle], obstacles: list[Obstacle]) -> str | None:
    """Figures may never stand in an impassable gap of another unit, even when deployed."""
    for index, figure in enumerate(figures):
        for unit in obstacles:
            if any(in_gap(figure, a, b) for a, b in gap_pairs(unit)):
                return f"Figure {index + 1} is in the gap between two figures of another unit."
    return None


def manoeuvre_problem(
    figures: list[Circle],
    obstacles: list[Obstacle],
    terrain: tuple[SagaTerrainPiece, ...] = (),
) -> str | None:
    """A manoeuvre starts in open terrain, every figure further than L from every enemy figure."""
    if any(difficult(p) and touches(f, p) for f in figures for p in terrain):
        return "A unit can only manoeuvre from open terrain."
    for unit in obstacles:
        if unit.enemy and any(
            within(own, enemy, BANDS["L"]) for own in figures for enemy in unit.figures
        ):
            return "A unit can only manoeuvre while further than L from every enemy figure."
    return None


def movement_problem(
    starts: list[Circle],
    ends: list[Circle],
    mounted: bool,
    obstacles: list[Obstacle],
    *,
    terrain: tuple[SagaTerrainPiece, ...] = (),
    manoeuvre: bool = False,
    reduced: bool = False,
) -> str | None:
    """Why moving a unit's figures from ``starts`` to ``ends`` is illegal, or None. ``reduced``:
    the opponent spent a fatigue to limit this move to S (p.32)."""
    slowed = any(
        difficult(piece) and path_touches(start, end, piece)
        for start, end in zip(starts, ends, strict=True)
        for piece in terrain
    )
    if slowed and manoeuvre:
        return "A manoeuvre must stay in open terrain for the whole move."
    allowance, label = (BANDS["S"], "S") if slowed or reduced else move_allowance(mounted)
    reason = (
        " because the unit moves in uneven or dangerous terrain"
        if slowed
        else " because the opponent spent a fatigue to limit the move"
        if reduced
        else ""
    )
    for index, (start, end) in enumerate(zip(starts, ends, strict=True)):
        number = index + 1
        if (end.x - start.x) ** 2 + (end.y - start.y) ** 2 > allowance * allowance:
            return f"Figure {number} would move further than {label}{reason}."
        if not wholly_inside(end, 0, 0, TABLE_WIDTH, TABLE_DEPTH):
            return f"Figure {number} would leave the battlefield."
        path = ((start.x, start.y), (end.x, end.y))
        for unit in obstacles:
            for other in unit.figures:
                reach = start.r + other.r
                distance2 = point_segment_distance2((other.x, other.y), *path)
                if unit.enemy:
                    if distance2 <= reach * reach:
                        return f"Figure {number} would come into contact with an enemy figure."
                    if manoeuvre and distance2 <= (reach + BANDS["L"]) ** 2:
                        return f"Figure {number} would come within L of an enemy figure during the manoeuvre."
                elif distance2 < reach * reach:
                    return f"Figure {number} would cross a figure of another unit."
                elif within(end, other, 0):
                    return f"Figure {number} would end in contact with another friendly unit."
            for a, b in gap_pairs(unit):
                reach = start.r + a.r
                if boxes_apart(*path, (a.x, a.y), (b.x, b.y), reach):
                    continue
                if segment_distance2(*path, (a.x, a.y), (b.x, b.y)) < reach * reach:
                    return f"Figure {number} would pass through a gap between two figures of another unit."
    for index, figure in enumerate(ends):
        if any(overlaps(figure, other) for other in ends[:index]):
            return f"Figure {index + 1} would overlap another figure of its unit."
    return formation_problem(ends, mounted, ordered=False)
