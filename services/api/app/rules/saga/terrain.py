"""Clash of Warlords terrain: catalog, setup placement, and movement effects (MVP M4; R05, R06).

Terrain traits are independent: height (low/high), difficulty (open/uneven/dangerous), cover
(none/light/solid), and size (small/large). A figure is in a piece of terrain when any part of its
base is inside it (p.35).

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- Every piece is a circle. Small pieces are 4 to 8 inches across, so they fit the M+VS square and
  are never narrower than S (Q01); large pieces are 6 to 12 inches across, fitting the L square and
  never narrower than M (p.35).
- Height and cover are recorded for sight and combat (M5); they have no effect yet.
- No impassable preset exists in Clash, so impassable terrain is not modelled yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.geometry import INCH, Circle, point_segment_distance2, wholly_inside
from app.protocol_generated import SagaTerrainPiece
from app.rules.saga.deployment import BANDS, TABLE_DEPTH, TABLE_WIDTH

Size = Literal["small", "large"]


@dataclass(frozen=True)
class TerrainType:
    id: str
    name: str
    height: Literal["low", "high"]
    difficulty: Literal["open", "uneven", "dangerous"]
    cover: Literal["none", "light", "solid"]
    max_count: int
    sizes: tuple[Size, ...]


# Clash of Warlords terrain table (p.48). Only one large piece of each type may be placed.
CLASH_TERRAIN: tuple[TerrainType, ...] = (
    TerrainType("fields", "Fields or scrubland", "low", "uneven", "light", 2, ("small", "large")),
    TerrainType("hill", "Hill", "high", "open", "none", 1, ("large",)),
    TerrainType("marsh", "Marsh or fen", "low", "dangerous", "none", 2, ("small",)),
    TerrainType("rocky_ground", "Rocky ground", "low", "uneven", "solid", 1, ("small",)),
    TerrainType("ruins", "Ruins", "high", "uneven", "solid", 1, ("small",)),
    TerrainType("steep_hill", "Steep hill", "high", "uneven", "none", 1, ("large",)),
    TerrainType("woods", "Woods", "high", "uneven", "light", 3, ("small", "large")),
)
TERRAIN_TYPES = {t.id: t for t in CLASH_TERRAIN}
DIAMETERS: dict[Size, tuple[int, int]] = {
    "small": (BANDS["S"], BANDS["M"] + BANDS["VS"]),
    "large": (BANDS["M"], BANDS["L"]),
}
MIN_PIECES_BEFORE_MOVE = 3


def footprint(piece: SagaTerrainPiece) -> Circle:
    return Circle(piece["x_q"], piece["y_q"], piece["radius_q"])


def placement_problem(
    type_id: str,
    size: str,
    diameter: int,
    centre: tuple[int, int],
    pieces: tuple[SagaTerrainPiece, ...],
) -> str | None:
    """Why a new piece cannot be placed here (setup, p.48), or None."""
    kind = TERRAIN_TYPES.get(type_id)
    if kind is None:
        return "That terrain is not part of this scenario."
    if size not in kind.sizes:
        return f"{kind.name} comes in {' or '.join(kind.sizes)} pieces only."
    low, high = DIAMETERS[size]  # type: ignore[index]
    if not low <= diameter <= high:
        return (
            f"A {size} piece is {low // INCH} to {high // INCH} inches across "
            f"(this one is {diameter / INCH:g})."
        )
    same = [p for p in pieces if p["type_id"] == type_id]
    if len(same) >= kind.max_count:
        return f"The table already has the maximum of {kind.max_count} {kind.name}."
    if size == "large" and any(p["size"] == "large" for p in same):
        return f"Only one large {kind.name} may be placed."
    return position_problem(Circle(centre[0], centre[1], diameter // 2), pieces, None)


def position_problem(
    circle: Circle, pieces: tuple[SagaTerrainPiece, ...], ignore_id: str | None
) -> str | None:
    """Terrain stays on the table and at least S away from every other piece."""
    if not wholly_inside(circle, 0, 0, TABLE_WIDTH, TABLE_DEPTH):
        return "Terrain must lie wholly on the table."
    for piece in pieces:
        if piece["id"] == ignore_id:
            continue
        reach = BANDS["S"] + circle.r + piece["radius_q"]
        if (circle.x - piece["x_q"]) ** 2 + (circle.y - piece["y_q"]) ** 2 < reach * reach:
            return "Terrain must be at least S away from every other piece."
    return None


def touches(figure: Circle, piece: SagaTerrainPiece) -> bool:
    """Part of the figure's base is inside the piece (p.35, location of figures)."""
    reach = figure.r + piece["radius_q"]
    return (figure.x - piece["x_q"]) ** 2 + (figure.y - piece["y_q"]) ** 2 < reach * reach


def path_touches(start: Circle, end: Circle, piece: SagaTerrainPiece) -> bool:
    """The base is in the piece at some point of a straight move from ``start`` to ``end``."""
    reach = start.r + piece["radius_q"]
    centre = (piece["x_q"], piece["y_q"])
    return point_segment_distance2(centre, (start.x, start.y), (end.x, end.y)) < reach * reach


def difficult(piece: SagaTerrainPiece) -> bool:
    return TERRAIN_TYPES[piece["type_id"]].difficulty != "open"


def end_fatigue(
    ends: list[Circle], mounted: bool, pieces: tuple[SagaTerrainPiece, ...]
) -> list[str]:
    """Fatigue causes for a unit ending its move with any figure in terrain (pp.35, 39)."""
    inside = [p for p in pieces if any(touches(figure, p) for figure in ends)]
    causes = []
    if any(TERRAIN_TYPES[p["type_id"]].difficulty == "dangerous" for p in inside):
        causes.append("dangerous_terrain")
    # Horses: ending in uneven terrain costs a fatigue; dangerous terrain counts as uneven too.
    if mounted and any(difficult(p) for p in inside):
        causes.append("horse_terrain")
    return causes
