"""Deployment geometry and the Clash of Warlords unit quota (MVP M2; R04, R07, Q11).

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- Deployment Method A only: whole bases between S and L from the owner's long edge.
- Round bases only (pack ``bases``), no terrain yet.
"""

from __future__ import annotations

from app.geometry import (
    INCH,
    Q_PER_MM,
    Circle,
    connected,
    fits_within,
    overlaps,
    wholly_inside,
    within,
)
from app.rules.packs.models import Pack, Profile

Zone = tuple[int, int, int, int]  # x0, y0, x1, y1 in q
BANDS = {"VS": 2 * INCH, "S": 4 * INCH, "M": 6 * INCH, "L": 12 * INCH}
TABLE_WIDTH = 48 * INCH
TABLE_DEPTH = 36 * INCH


def deployment_zone(seat_index: int) -> Zone:
    """Method A: seat-1 deploys from the near long edge (y = 0), seat-2 from the far one."""
    near, far = BANDS["S"], BANDS["L"]
    if seat_index == 0:
        return (0, near, TABLE_WIDTH, far)
    return (0, TABLE_DEPTH - far, TABLE_WIDTH, TABLE_DEPTH - near)


def base_radius(pack: Pack, mounted: bool) -> int:
    sizes = pack.manifest.bases
    diameter_mm = sizes.mounted_mm if mounted else sizes.foot_mm
    return diameter_mm * Q_PER_MM // 2


def formation_problem(figures: list[Circle], mounted: bool, *, ordered: bool = True) -> str | None:
    """Unit formation (p.8): a chain with no gap over VS, base edge to base edge, and every base
    wholly inside a circle of radius S (M when mounted) centred on a reference figure (I03).

    ``ordered`` adds the deployment rule that each figure after the first is within VS of a figure
    already placed."""
    if ordered:
        for index in range(1, len(figures)):
            if not any(within(figures[index], figures[j], BANDS["VS"]) for j in range(index)):
                return f"Figure {index + 1} must be within VS of a figure already placed."
    elif not connected(figures, BANDS["VS"]):
        # Rearranging a draft does not prescribe placement order. A connected graph has a
        # traversal in which every subsequent figure neighbors one already placed.
        return "The unit must form one connected group within VS."
    reach, label = (BANDS["M"], "M") if mounted else (BANDS["S"], "S")
    if not any(all(fits_within(ref, other, reach) for other in figures) for ref in figures):
        return (
            f"The unit must fit inside a circle of radius {label} centred on one of its figures."
        )
    return None


def placement_problem(figures: list[Circle], zone: Zone, others: list[Circle]) -> str | None:
    for index, figure in enumerate(figures):
        if not wholly_inside(figure, *zone):
            return f"Figure {index + 1} is not wholly inside your deployment zone."
        if any(overlaps(figure, other) for other in others):
            return f"Figure {index + 1} overlaps another figure."
        if any(overlaps(figure, figures[j]) for j in range(index)):
            return f"Figure {index + 1} overlaps a figure of the same unit."
    return None


def unit_count_range(profile: Profile, figures: int) -> tuple[int, int] | None:
    """How many legal units ``figures`` of one profile can form, or None if none partition works."""
    if figures == 0:
        return (0, 0)
    sizes = profile.unit_figures
    low, high = (figures + sizes.max - 1) // sizes.max, figures // sizes.min
    return (low, high) if low <= high else None


def pool_unit_range(pack: Pack, pool: dict[str, int]) -> tuple[int, int] | None:
    """The fewest and most legal units the pool can form, or None if it cannot be split at all.

    Every count in between is possible too: each profile's range is contiguous.
    """
    profiles = {p.id: p for p in pack.profiles}
    low = high = 0
    for profile_id, count in pool.items():
        span = unit_count_range(profiles[profile_id], count)
        if span is None:
            return None
        low, high = low + span[0], high + span[1]
    return low, high


def can_form(pack: Pack, pool: dict[str, int], units: int | None) -> bool:
    """The pool can be split into legal units; into exactly ``units`` of them when given."""
    span = pool_unit_range(pack, pool)
    return span is not None and (units is None or span[0] <= units <= span[1])


def batch_sizes(declared_units: int) -> tuple[int, int]:
    """Clash (Q11): the first player's first batch includes the Warlord; the second is the rest."""
    first = (declared_units + 1) // 2
    return first, declared_units - first
