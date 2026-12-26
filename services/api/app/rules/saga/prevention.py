"""Casualty prevention by special rules (P11.2; CORE-2022 p.36, owner ruling Q02).

When a unit must remove casualties, its owner may first use:
- Resilience(X): take one fatigue to cancel up to X casualties, repeatedly. Never while exhausted;
  the last exchange may bring the unit exactly to exhaustion (Q02), and no exchange may cancel
  nothing.
- Bodyguards: remove a friendly Hearthguard figure within S instead of one of the unit's own.
  Those figures are slain (they score) but are not the unit's losses: a melee outcome ignores
  them. There is no recursive transfer: only the unit with Bodyguards redirects.

The incoming count is never cut down to the unit's size before prevention (rules-coverage R21):
a Warlord facing three casualties must prevent all three to survive.
"""

from __future__ import annotations

from dataclasses import replace
from math import ceil
from typing import TYPE_CHECKING, Any, cast

from app.engine import DomainEvent, Rejection
from app.geometry import Circle, connected, within
from app.protocol_generated import CasualtyPrevention, SagaUnit
from app.rules.packs.models import Pack
from app.rules.saga.deployment import BANDS

if TYPE_CHECKING:
    from app.rules.saga import SagaState

EXHAUSTION = 3


def _circle(figure: Any) -> Circle:
    return Circle(figure["x_q"], figure["y_q"], figure["radius_q"])


def _profile(pack: Pack, unit: SagaUnit) -> Any:
    return next(p for p in pack.profiles if p.id == unit["profile_id"])


def resilience_x(pack: Pack, unit: SagaUnit) -> int:
    if "resilience" not in _profile(pack, unit).special_rule_ids:
        return 0
    rule = next(r for r in pack.special_rules if r.id == "resilience")
    return rule.parameter or 1


def resilience_max(x: int, fatigue: int, count: int) -> int:
    """Exchanges available against ``count`` casualties: one fatigue each, up to exhaustion."""
    if x <= 0 or count <= 0 or fatigue >= EXHAUSTION:
        return 0
    return min(EXHAUSTION - fatigue, ceil(count / x))


def bodyguard_ids(pack: Pack, state: SagaState, unit: SagaUnit) -> list[str]:
    """Friendly Hearthguard figures within S of the unit, if it has Bodyguards."""
    if "bodyguards" not in _profile(pack, unit).special_rule_ids:
        return []
    own = [_circle(f) for f in unit["figures"]]
    return [
        f["id"]
        for other in state.units
        if other["seat_id"] == unit["seat_id"]
        and other["id"] != unit["id"]
        and _profile(pack, other).troop_class == "hearthguards"
        for f in other["figures"]
        if any(within(_circle(f), c, BANDS["S"]) for c in own)
    ]


def prevention(
    pack: Pack, state: SagaState, unit: SagaUnit, count: int
) -> CasualtyPrevention | None:
    """The prevention open to ``unit`` against ``count`` casualties, or None."""
    if count <= 0:
        return None
    x = resilience_x(pack, unit)
    exchanges = resilience_max(x, unit["fatigue"], count)
    guards = bodyguard_ids(pack, state, unit)
    if not exchanges and not guards:
        return None
    return {"resilience_x": x, "resilience_max": exchanges, "bodyguard_ids": guards}


def own_losses(count: int, size: int, x: int, exchanges: int, guards: int) -> int:
    """Figures the unit itself still loses after Resilience and Bodyguards."""
    remaining = count - min(count, exchanges * x)
    return min(size, max(0, remaining - guards))


def apply(state: SagaState, events: list[DomainEvent]) -> SagaState:
    """Fatigue, removals, and destruction from ``events``, for decisions that follow them."""
    units = list(state.units)
    for event in events:
        p = event.payload
        if event.type == "FATIGUE_CHANGED":
            units = [
                {**u, "fatigue": p["fatigue"]} if u["id"] == p["unit_id"] else u for u in units
            ]
        elif event.type == "CASUALTIES_REMOVED":
            gone = set(p["figure_ids"])
            units = [
                {**u, "figures": [f for f in u["figures"] if f["id"] not in gone]}
                if u["id"] == p["unit_id"]
                else u
                for u in units
            ]
        elif event.type == "UNIT_DESTROYED":
            units = [u for u in units if u["id"] != p["unit_id"]]
    return replace(state, units=tuple(cast(SagaUnit, u) for u in units))


def resolve(
    pack: Pack,
    state: SagaState,
    unit: SagaUnit,
    count: int,
    offered: CasualtyPrevention | None,
    payload: Any,
) -> tuple[list[DomainEvent], int, int] | Rejection:
    """Validate the owner's prevention choice. Returns the Resilience fatigue and Bodyguards
    events, the casualties Resilience cancelled, and how many figures the unit itself loses."""
    exchanges = int(payload.get("resilience", 0))
    guards = list(payload.get("bodyguard_ids", []))
    if offered is None:
        if exchanges or guards:
            return Rejection("no_prevention", "This unit has no Resilience or Bodyguards to use.")
        return [], 0, min(len(unit["figures"]), count)
    x = offered["resilience_x"]
    if exchanges > offered["resilience_max"]:
        return Rejection(
            "invalid_prevention",
            f"Resilience allows at most {offered['resilience_max']} fatigue here.",
        )
    cancelled = min(count, exchanges * x)
    if len(set(guards)) != len(guards) or not set(guards) <= set(offered["bodyguard_ids"]):
        return Rejection(
            "invalid_prevention", "Bodyguards can only take friendly Hearthguards within S."
        )
    if len(guards) > count - cancelled:
        return Rejection("invalid_prevention", "More Bodyguards than casualties left to take.")
    events: list[DomainEvent] = []
    fatigue = unit["fatigue"]
    for _ in range(exchanges):
        fatigue += 1
        events.append(
            DomainEvent(
                "FATIGUE_CHANGED",
                {"unit_id": unit["id"], "fatigue": fatigue, "reason": "resilience"},
                unit["seat_id"],
            )
        )
    for guard_unit in state.units:
        taken = [f["id"] for f in guard_unit["figures"] if f["id"] in guards]
        if not taken:
            continue
        left = [f for f in guard_unit["figures"] if f["id"] not in taken]
        if left and not connected([_circle(f) for f in left], BANDS["VS"]):
            return Rejection(
                "invalid_prevention",
                "Those Hearthguards would break their unit's chain; choose others.",
            )
        events.append(
            DomainEvent(
                "CASUALTIES_REMOVED",
                {"unit_id": guard_unit["id"], "figure_ids": taken, "cause": "bodyguards"},
                unit["seat_id"],
            )
        )
        if not left:
            events.append(
                DomainEvent(
                    "UNIT_DESTROYED",
                    {"unit_id": guard_unit["id"], "seat_id": guard_unit["seat_id"]},
                )
            )
            events.extend(_destruction_fatigue(apply(state, events), guard_unit))
    losses = own_losses(count, len(unit["figures"]), x, exchanges, len(guards))
    return events, cancelled, losses


def _destruction_fatigue(state: SagaState, destroyed: SagaUnit) -> list[DomainEvent]:
    """Every friendly unit within S of the destroyed unit's last positions takes a fatigue."""
    lost = [_circle(f) for f in destroyed["figures"]]
    events = []
    for friend in state.units:
        if friend["seat_id"] != destroyed["seat_id"] or friend["id"] == destroyed["id"]:
            continue
        near = any(within(_circle(f), g, BANDS["S"]) for f in friend["figures"] for g in lost)
        if near and friend["fatigue"] < EXHAUSTION:
            events.append(
                DomainEvent(
                    "FATIGUE_CHANGED",
                    {
                        "unit_id": friend["id"],
                        "fatigue": friend["fatigue"] + 1,
                        "reason": "unit_destroyed",
                    },
                )
            )
    return events
