"""Recruitment and unit organization for a pack (R03, P02.2; CORE-2022 pp.44-47).

A warband spends exactly the agreed points on whole bundles of the pack's troop profiles and
gets its Warlord free. Before forming units it may make one exchange: half a bundle of one
troop type for half a bundle of another. The result is a recruitment pool of individual
figures with stable IDs. Units are formed from that pool during deployment and checked by
``organize_unit``; recruitment never fixes unit sizes or equipment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.rules.packs import derive
from app.rules.packs.models import Pack, Profile


@dataclass(frozen=True)
class Exchange:
    give: str
    take: str


@dataclass(frozen=True)
class Recruitment:
    bundles: dict[str, int]
    exchange: Exchange | None
    figures: dict[str, int]  # profile id -> recruited figure count, Warlord included


def bundle_profiles(pack: Pack) -> dict[str, Profile]:
    return {p.id: p for p in pack.profiles if p.figures_per_point is not None}


def warlord_profile(pack: Pack) -> Profile:
    return next(p for p in pack.profiles if p.role == "warlord")


def recruit(
    pack: Pack, points: int, bundles: dict[str, int], exchange: Exchange | None
) -> Recruitment | str:
    """The recruited figures, or why this recruitment is illegal."""
    rules = pack.manifest.recruitment
    if not rules.min_points <= points <= rules.max_points:
        return f"The game must be {rules.min_points} to {rules.max_points} points."
    troops = bundle_profiles(pack)
    for profile_id, count in bundles.items():
        if profile_id not in troops:
            return f"{profile_id} cannot be recruited with points."
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            return f"Points for {profile_id} must be a whole non-negative number."
    spent = sum(bundles.values())
    if spent != points:
        return f"Recruitment spends {spent} points; this game is {points} points."

    figures = {warlord_profile(pack).id: 1}
    for profile_id, count in bundles.items():
        if count:
            figures[profile_id] = count * _per_point(troops[profile_id])

    if exchange is not None:
        if rules.half_bundle_exchanges < 1:
            return "This pack allows no exchanges."
        if exchange.give not in troops or exchange.take not in troops:
            return "An exchange trades between recruitable troop types."
        if exchange.give == exchange.take:
            return "An exchange needs two different troop types."
        give = _per_point(troops[exchange.give]) // 2
        take = _per_point(troops[exchange.take]) // 2
        if figures.get(exchange.give, 0) < give:
            return f"An exchange needs {give} {troops[exchange.give].name} to give."
        figures[exchange.give] -= give
        figures[exchange.take] = figures.get(exchange.take, 0) + take
        figures = {k: v for k, v in figures.items() if v}
    return Recruitment(dict(bundles), exchange, figures)


def _per_point(profile: Profile) -> int:
    assert profile.figures_per_point is not None
    return profile.figures_per_point


def figure_ids(seat_id: str, figures: dict[str, int]) -> dict[str, list[str]]:
    """Stable figure identities for a recruitment pool, e.g. ``seat-1/levies/3``."""
    return {
        profile_id: [f"{seat_id}/{profile_id}/{n}" for n in range(1, count + 1)]
        for profile_id, count in sorted(figures.items())
    }


def organize_unit(pack: Pack, pool: dict[str, list[str]], loadout_id: str, size: int) -> str | None:
    """Why ``size`` figures of ``loadout_id`` cannot form a unit from ``pool``, or None.

    Recruitment sizes apply here (Warlord alone, troops 4..12); casualties may later reduce a
    deployed unit below them.
    """
    loadout = next((x for x in pack.loadouts if x.id == loadout_id), None)
    if loadout is None:
        return f"Unknown loadout {loadout_id}."
    profile = next(p for p in pack.profiles if p.id == loadout.profile_id)
    try:
        derive(pack, profile, loadout.equipment_ids)
    except ValueError as exc:
        return str(exc)
    sizes = profile.unit_figures
    if not sizes.min <= size <= sizes.max:
        return f"A {profile.name} unit has {sizes.min} to {sizes.max} figures."
    available = len(pool.get(profile.id, []))
    if size > available:
        return f"Only {available} {profile.name} figures are left to deploy."
    return None


def recruitment_payload(seat_id: str, recruitment: Recruitment) -> dict[str, Any]:
    exchange = recruitment.exchange
    return {
        "seat_id": seat_id,
        "bundles": [
            {"profile_id": profile_id, "points": count}
            for profile_id, count in sorted(recruitment.bundles.items())
            if count
        ],
        "exchange": None if exchange is None else {"give": exchange.give, "take": exchange.take},
        "figures": [
            {"profile_id": profile_id, "count": count}
            for profile_id, count in sorted(recruitment.figures.items())
        ],
    }
