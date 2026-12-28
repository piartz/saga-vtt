"""Movement for move activations and manoeuvres (MVP M3; R04, R14).

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- Terrain (M4): a unit with any figure in uneven or dangerous terrain at any point of the move,
  starting, crossing, or ending, moves at most S (pp.18, 35); otherwise M, or L when mounted.
  A manoeuvre must start in and stay in open terrain.
- An L move may be split into two M moves (p.17): a full M to a turning point, then up to M.
  A move limited to S (terrain or the opponent's fatigue) is one straight S. Charges never bend.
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


# A turning point must end the first M stick: within one quantum, for client rounding.
FIRST_LEG_TOLERANCE = 1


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
    vias: list[Circle | None] | None = None,
) -> str | None:
    """Why moving a unit's figures from ``starts`` to ``ends`` is illegal, or None. ``reduced``:
    the opponent spent a fatigue to limit this move to S (p.32). ``vias``: each figure's turning
    point when it splits an L move into two M moves (p.17), or None for a straight move."""
    turns = vias or [None] * len(starts)
    legs = [
        [(start, via), (via, end)] if via is not None else [(start, end)]
        for start, via, end in zip(starts, turns, ends, strict=True)
    ]
    slowed = any(
        difficult(piece) and path_touches(a, b, piece)
        for figure_legs in legs
        for a, b in figure_legs
        for piece in terrain
    )
    if slowed and manoeuvre:
        return "A manoeuvre must stay in open terrain for the whole move."
    if any(via is not None for via in turns):
        if not mounted:
            return "Only a unit that moves L can split its move into two M moves."
        if slowed:
            return "In uneven or dangerous terrain the unit moves at most S, in a straight line."
        if reduced:
            return "A move limited to S cannot be split into two moves."
    allowance, label = (BANDS["S"], "S") if slowed or reduced else move_allowance(mounted)
    reason = (
        " because the unit moves in uneven or dangerous terrain"
        if slowed
        else " because the opponent spent a fatigue to limit the move"
        if reduced
        else ""
    )
    for index, (start, via, end) in enumerate(zip(starts, turns, ends, strict=True)):
        number = index + 1
        if via is None:
            if (end.x - start.x) ** 2 + (end.y - start.y) ** 2 > allowance * allowance:
                return f"Figure {number} would move further than {label}{reason}."
        else:
            first = (via.x - start.x) ** 2 + (via.y - start.y) ** 2
            if not (BANDS["M"] - FIRST_LEG_TOLERANCE) ** 2 <= first <= BANDS["M"] ** 2:
                return f"Figure {number} must move a full M before turning."
            if (end.x - via.x) ** 2 + (end.y - via.y) ** 2 > BANDS["M"] ** 2:
                return f"Figure {number} would move further than M after turning."
            if not wholly_inside(via, 0, 0, TABLE_WIDTH, TABLE_DEPTH):
                return f"Figure {number} would leave the battlefield."
        if not wholly_inside(end, 0, 0, TABLE_WIDTH, TABLE_DEPTH):
            return f"Figure {number} would leave the battlefield."
        for a_leg, b_leg in legs[index]:
            problem = _path_problem(number, start, end, a_leg, b_leg, obstacles, manoeuvre)
            if problem:
                return problem
    for index, figure in enumerate(ends):
        if any(overlaps(figure, other) for other in ends[:index]):
            return f"Figure {index + 1} would overlap another figure of its unit."
    return formation_problem(ends, mounted, ordered=False)


def _path_problem(
    number: int,
    start: Circle,
    end: Circle,
    a_leg: Circle,
    b_leg: Circle,
    obstacles: list[Obstacle],
    manoeuvre: bool,
) -> str | None:
    """Other units' figures and gaps along one straight leg of a figure's move."""
    path = ((a_leg.x, a_leg.y), (b_leg.x, b_leg.y))
    for unit in obstacles:
        for other in unit.figures:
            reach = start.r + other.r
            distance2 = point_segment_distance2((other.x, other.y), *path)
            if unit.enemy:
                if distance2 <= reach * reach:
                    return f"Figure {number} would come into contact with an enemy figure."
                # A manoeuvre starts further than L away and stays at least L away (p.19).
                if manoeuvre and distance2 < (reach + BANDS["L"]) ** 2:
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
                return (
                    f"Figure {number} would pass through a gap between two figures of another unit."
                )
    return None
