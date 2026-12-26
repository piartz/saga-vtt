"""Charges, melee, and withdrawal (MVP M5b; R15, R18-R20; pp.20-21, 26-32).

A charge declares one enemy unit. The server suggests a placement: the first figure moved makes base
contact, later figures contact the target if they can and otherwise close in while keeping the
formation. The player may adjust it; ``CHARGE_UNIT`` validates the submitted order. The melee
follows at once: pools, an alternating Saga ability step, attack and defence rolls for both
sides, casualties (defender first), the outcome, end-of-combat fatigue, and the withdrawal.

A charged unit may close ranks first (p.26) unless its equipment forbids it (Q05): it discards
half its attack dice, rounded up, before the cap of 16, and counts as in solid cover for the melee.

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- Bases touch when their edges are 0 to CONTACT_TOLERANCE apart (an interim bound; ADR 0004
  leaves the final tolerance to P03.3).
- ``CHARGE_UNIT`` checks paths, contact for the first figure, the chain to figures already moved,
  and the circle around the first figure, but not that every later figure contacted the target
  whenever it could; the server's suggestion does contact whenever its sampled positions allow.
- Withdrawal moves the whole unit as one: S directly away, else other directions, else shorter;
  if it cannot move at all, the opponent steps back just enough to break contact.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from app.engine import Decision, DomainEvent, DrawRequest, Plan, Rejection
from app.geometry import (
    Circle,
    boxes_apart,
    connected,
    fits_within,
    overlaps,
    point_segment_distance2,
    segment_distance2,
    wholly_inside,
    within,
)
from app.protocol_generated import (
    SagaMelee,
    SagaMeleeResult,
    SagaMeleeSide,
    SagaTerrainPiece,
    SagaUnit,
)
from app.rules.packs import attack_dice, derive_loadout
from app.rules.packs.models import Pack
from app.rules.saga.deployment import BANDS, TABLE_DEPTH, TABLE_WIDTH
from app.rules.saga.movement import Obstacle, gap_pairs, obstacles
from app.rules.saga.prevention import apply, prevention, resolve
from app.rules.saga.shooting import cover
from app.rules.saga.terrain import difficult, path_touches, touches

if TYPE_CHECKING:
    from app.rules.saga import SagaState

CONTACT_TOLERANCE = 5  # q: 0.5 mm
MAX_MELEE_POOL = 16
EXHAUSTION = 3
MELEE_EVENTS = frozenset(
    {"MELEE_STARTED", "RANKS_DECIDED", "MELEE_ROLLED", "CASUALTIES_REQUIRED", "UNIT_WITHDREW"}
)


def touching(a: Circle, b: Circle) -> bool:
    """Base contact: the bases do not overlap and their edges are at most the tolerance apart."""
    reach = a.r + b.r
    d2 = (a.x - b.x) ** 2 + (a.y - b.y) ** 2
    return reach * reach <= d2 <= (reach + CONTACT_TOLERANCE) ** 2


def near(a: Circle, b: Circle) -> bool:
    """Touching or overlapping."""
    reach = a.r + b.r + CONTACT_TOLERANCE
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 <= reach * reach


def _circle(figure: Any) -> Circle:
    return Circle(figure["x_q"], figure["y_q"], figure["radius_q"])


def in_contact(a: SagaUnit, b: SagaUnit) -> bool:
    return any(near(_circle(f), _circle(g)) for f in a["figures"] for g in b["figures"])


# Charges.


def charge_allowance(starts: list[Circle], is_mounted: bool, terrain: Any, slowed: bool) -> int:
    if slowed or any(difficult(p) and touches(c, p) for c in starts for p in terrain):
        return BANDS["S"]
    return BANDS["L"] if is_mounted else BANDS["M"]


def _path_problem(
    start: Circle,
    end: Circle,
    target: list[Circle],
    others: list[Obstacle],
) -> str | None:
    a, b = (start.x, start.y), (end.x, end.y)
    if not wholly_inside(end, 0, 0, TABLE_WIDTH, TABLE_DEPTH):
        return "would leave the battlefield"
    for t in target:
        if point_segment_distance2((t.x, t.y), a, b) < (start.r + t.r) ** 2:
            return "would pass through a figure of the target unit"
    for unit in others:
        for o in unit.figures:
            if boxes_apart(a, b, (o.x, o.y), (o.x, o.y), start.r + o.r + CONTACT_TOLERANCE):
                continue
            d2 = point_segment_distance2((o.x, o.y), a, b)
            if unit.enemy:
                if d2 <= (start.r + o.r + CONTACT_TOLERANCE) ** 2:
                    return "would come into contact with another enemy unit"
            elif d2 < (start.r + o.r) ** 2:
                return "would cross a figure of another unit"
            elif near(end, o):
                return "would end in contact with another friendly unit"
        for p, q in gap_pairs(unit):
            if boxes_apart(a, b, (p.x, p.y), (q.x, q.y), start.r + p.r):
                continue
            if segment_distance2(a, b, (p.x, p.y), (q.x, q.y)) < (start.r + p.r) ** 2:
                return "would pass through a gap between two figures of another unit"
    return None


def charge_problem(
    starts: list[Circle],
    ends: list[Circle],
    is_mounted: bool,
    target: list[Circle],
    others: list[Obstacle],
    terrain: tuple[SagaTerrainPiece, ...],
    reduced: bool = False,
) -> str | None:
    """Why a charge with figures moved in this order (starts[i] -> ends[i]) is illegal, or None.
    ``reduced``: the opponent spent a fatigue to limit the charge to S (p.32)."""
    slowed = reduced or any(
        difficult(p) and path_touches(s, e, p)
        for s, e in zip(starts, ends, strict=True)
        for p in terrain
    )
    allowance = charge_allowance(starts, is_mounted, terrain, slowed)
    label = {BANDS["S"]: "S", BANDS["M"]: "M", BANDS["L"]: "L"}[allowance]
    radius, rlabel = (BANDS["M"], "M") if is_mounted else (BANDS["S"], "S")
    for index, (start, end) in enumerate(zip(starts, ends, strict=True)):
        n = index + 1
        if (end.x - start.x) ** 2 + (end.y - start.y) ** 2 > allowance * allowance:
            return f"Figure {n} would charge further than {label}."
        problem = _path_problem(start, end, target, others)
        if problem:
            return f"Figure {n} {problem}."
        if index == 0:
            if not any(touching(end, t) for t in target):
                return "The first figure moved must end in base contact with the target unit."
            continue
        if not any(within(end, ends[j], BANDS["VS"]) for j in range(index)):
            return f"Figure {n} must end within VS of a figure that has already charged."
        if not fits_within(ends[0], end, radius):
            return f"Figure {n} must end within {rlabel} of the first figure moved."
        if any(overlaps(end, ends[j]) for j in range(index)):
            return f"Figure {n} would overlap another figure of its unit."
    return None


def _candidates_around(
    centre: Circle, radius: int, gap: int, steps: int = 24
) -> list[tuple[int, int]]:
    out = []
    distance = centre.r + radius + gap
    for k in range(steps):
        angle = 2 * math.pi * k / steps
        out.append(
            (
                round(centre.x + distance * math.cos(angle)),
                round(centre.y + distance * math.sin(angle)),
            )
        )
    return out


def suggest_charge(
    figures: list[Any],
    is_mounted: bool,
    target: list[Circle],
    others: list[Obstacle],
    terrain: tuple[SagaTerrainPiece, ...],
    reduced: bool = False,
) -> list[dict[str, int | str]] | None:
    """A legal charge placement in move order, or None if no sampled first contact exists."""
    for slowed in (True,) if reduced else (False, True):
        placement = _suggest(figures, is_mounted, target, others, terrain, slowed)
        if placement is not None:
            starts = [_circle(next(f for f in figures if f["id"] == p["id"])) for p in placement]
            ends = [
                Circle(int(p["x_q"]), int(p["y_q"]), s.r)
                for p, s in zip(placement, starts, strict=True)
            ]
            if charge_problem(starts, ends, is_mounted, target, others, terrain, reduced) is None:
                return placement
    return None


def _suggest(
    figures: list[Any],
    is_mounted: bool,
    target: list[Circle],
    others: list[Obstacle],
    terrain: tuple[SagaTerrainPiece, ...],
    slowed: bool,
) -> list[dict[str, int | str]] | None:
    starts = {f["id"]: _circle(f) for f in figures}
    allowance = charge_allowance(list(starts.values()), is_mounted, terrain, slowed)
    radius = BANDS["M"] if is_mounted else BANDS["S"]

    def gap_to_target(c: Circle) -> float:
        return min(math.dist((c.x, c.y), (t.x, t.y)) - c.r - t.r for t in target)

    order = sorted(figures, key=lambda f: gap_to_target(starts[f["id"]]))
    placed: list[tuple[str, Circle]] = []

    def legal(start: Circle, end: Circle) -> bool:
        if (end.x - start.x) ** 2 + (end.y - start.y) ** 2 > allowance * allowance:
            return False
        if not slowed and any(difficult(p) and path_touches(start, end, p) for p in terrain):
            return False
        if _path_problem(start, end, target, others):
            return False
        if any(overlaps(end, c) for _, c in placed):
            return False
        if placed:
            first = placed[0][1]
            if not fits_within(first, end, radius) or not any(
                within(end, c, BANDS["VS"]) for _, c in placed
            ):
                return False
        return True

    for figure in order:
        start = starts[figure["id"]]
        contacts = [
            Circle(x, y, start.r)
            for t in sorted(target, key=lambda t: math.dist((t.x, t.y), (start.x, start.y)))
            for x, y in _candidates_around(t, start.r, 2)
        ]
        best = min(
            (c for c in contacts if touching_any(c, target) and legal(start, c)),
            key=lambda c: math.dist((c.x, c.y), (start.x, start.y)),
            default=None,
        )
        if best is None:
            if not placed:
                return None
            # Close in as far as legally possible: along the line to the nearest target figure,
            # or beside a figure that has already charged.
            nearest = min(target, key=lambda t: math.dist((t.x, t.y), (start.x, start.y)))
            span = math.dist((nearest.x, nearest.y), (start.x, start.y)) or 1.0
            line = [
                Circle(
                    round(start.x + (nearest.x - start.x) * step / span),
                    round(start.y + (nearest.y - start.y) * step / span),
                    start.r,
                )
                for step in [allowance * k / 12 for k in range(12, -1, -1)]
            ]
            beside = [
                Circle(x, y, start.r)
                for _, c in placed
                for x, y in _candidates_around(c, start.r, BANDS["VS"] // 4)
            ]
            options = [c for c in line + beside if legal(start, c)]
            if not options:
                return None
            best = min(options, key=gap_to_target)
        placed.append((figure["id"], best))
    return [{"id": fid, "x_q": c.x, "y_q": c.y} for fid, c in placed]


def touching_any(c: Circle, target: list[Circle]) -> bool:
    return any(touching(c, t) for t in target) and not any(overlaps(c, t) for t in target)


# Melee.


def _side(pack: Pack, unit: SagaUnit, fatigue: int, save_on: int) -> SagaMeleeSide:
    derived = derive_loadout(pack, unit["loadout_id"])
    pool = min(MAX_MELEE_POOL, attack_dice(len(unit["figures"]), derived.melee_aggression))
    armour = max(2, min(6, derived.melee_armour))
    return {
        "unit_id": unit["id"],
        "seat_id": unit["seat_id"],
        "starting_pool": pool,
        "attack_dice": pool,
        "defence_bonus": 0,
        "base_armour": derived.melee_armour,
        "armour": armour,
        "exhausted": fatigue >= EXHAUSTION,
        "save_on": save_on,
        "attack_rolls": [],
        "hits": None,
        "defence_rolls": [],
        "cancelled": None,
        "casualties": None,
        "removed_ids": [],
        "suggested_casualty_ids": [],
        "prevention": None,
        "resilience_cancelled": 0,
        "bodyguard_ids": [],
    }


def can_close_ranks(pack: Pack, unit: SagaUnit) -> bool:
    equipment = {e.id: e for e in pack.equipment}
    carried = derive_loadout(pack, unit["loadout_id"]).equipment_ids
    return not any(equipment[e].forbids_close_ranks for e in carried)


def start_melee(
    pack: Pack, attacker: SagaUnit, attacker_fatigue: int, defender: SagaUnit, terrain: Any
) -> SagaMelee:
    solid = cover(pack, defender, terrain) == "solid"
    ranks = can_close_ranks(pack, defender)
    return {
        "kind": "melee",
        "attacker_unit_id": attacker["id"],
        "target_unit_id": defender["id"],
        "attacker_seat_id": attacker["seat_id"],
        "defender_seat_id": defender["seat_id"],
        "step": "close_ranks" if ranks else "abilities",
        "next_seat_id": defender["seat_id"] if ranks else attacker["seat_id"],
        "passes": 0,
        "defender_cover": "solid" if solid else "none",
        "closed_ranks": False,
        "attacker": _side(pack, attacker, attacker_fatigue, 5),
        "defender": _side(pack, defender, defender["fatigue"], 4 if solid else 5),
    }


def _unit(state: SagaState, unit_id: str) -> SagaUnit:
    return next(u for u in state.units if u["id"] == unit_id)


def _roles(combat: SagaMelee, seat: str) -> tuple[str, str]:
    return (
        ("attacker", "defender") if seat == combat["attacker_seat_id"] else ("defender", "attacker")
    )


def _passed_on(combat: SagaMelee, seat: str, passed: bool) -> SagaMelee:
    other = (
        combat["defender_seat_id"]
        if seat == combat["attacker_seat_id"]
        else combat["attacker_seat_id"]
    )
    return {**combat, "next_seat_id": other, "passes": combat["passes"] + 1 if passed else 0}


def decide_melee(pack: Pack, state: SagaState, command: Any) -> Decision:
    combat = cast(SagaMelee, state.combat)
    seat = command.actor_player_id
    if command.type == "REMOVE_CASUALTIES":
        return _remove(pack, state, combat, seat, command.payload)
    if command.type == "CLOSE_RANKS" or combat["step"] == "close_ranks":
        return _close_ranks(pack, state, combat, seat, command)
    if combat["step"] != "abilities":
        return Rejection("wrong_step", "The melee is past its Saga ability step.")
    if seat != combat["next_seat_id"]:
        return Rejection("not_your_opportunity", "It is the other player's opportunity.")
    mine, theirs = _roles(combat, seat)
    if command.type == "PASS_COMBAT":
        updated = _passed_on(combat, seat, passed=True)
        if updated["passes"] >= 2:
            updated = _settle_skipped(updated)
        events = [DomainEvent("COMBAT_PASSED", {"seat_id": seat, "combat": updated}, seat)]
        if updated["passes"] >= 2:
            draws = _next_roll(updated)
            if draws:
                return Plan(tuple(events), draws=draws)
            return Plan((*events, *_casualties(pack, replace(state, combat=updated), {})))
        return Plan(tuple(events))
    if command.type == "USE_ENEMY_FATIGUE":
        enemy = _unit(state, combat[theirs]["unit_id"])  # type: ignore[literal-required]
        if enemy["fatigue"] == 0:
            return Rejection("no_fatigue", "The enemy unit has no fatigue to use.")
        effect = command.payload.get("effect", "raise_armour")
        updated = _passed_on(combat, seat, passed=False)
        if effect == "raise_armour":
            side = updated[mine]  # type: ignore[literal-required]
            updated = {**updated, mine: {**side, "armour": min(6, side["armour"] + 1)}}  # type: ignore[misc]
        else:
            side = updated[theirs]  # type: ignore[literal-required]
            updated = {**updated, theirs: {**side, "armour": max(2, side["armour"] - 1)}}  # type: ignore[misc]
        return Plan(
            (
                DomainEvent(
                    "COMBAT_FATIGUE_USED",
                    {"seat_id": seat, "unit_id": enemy["id"], "combat": updated},
                    seat,
                ),
                DomainEvent(
                    "FATIGUE_CHANGED",
                    {
                        "unit_id": enemy["id"],
                        "fatigue": enemy["fatigue"] - 1,
                        "reason": "used_by_enemy",
                    },
                ),
            )
        )
    die = next((d for d in state.dice if d["id"] == command.payload["die_id"]), None)
    ability = next(
        (a for a in pack.battle_board.abilities if die and a.id == die["ability_id"]), None
    )
    if die is None or die["seat_id"] != seat or die["state"] != "placed" or ability is None:
        return Rejection("invalid_die", "Choose a die on one of your Saga abilities.")
    if "melee" not in ability.timings or ability.effect != "combat_dice":
        return Rejection("wrong_timing", f"{ability.name} cannot be used in a melee.")
    assert die["value"] is not None and ability.dice is not None
    rare = pack.battle_board.face(die["value"]) == "rare"
    dice = ability.rare_dice if rare and ability.rare_dice else ability.dice
    updated = _passed_on(combat, seat, passed=False)
    side = updated[mine]  # type: ignore[literal-required]
    if command.payload.get("bonus", "attack") == "attack":
        side = {**side, "attack_dice": min(2 * side["starting_pool"], side["attack_dice"] + dice)}
    else:
        side = {**side, "defence_bonus": side["defence_bonus"] + dice}
    updated = {**updated, mine: side}  # type: ignore[misc]
    payload = {
        "seat_id": seat,
        "die_id": die["id"],
        "ability_id": ability.id,
        "dice": dice,
        "combat": updated,
    }
    return Plan((DomainEvent("COMBAT_ABILITY_TRIGGERED", payload, seat),))


def _close_ranks(
    pack: Pack, state: SagaState, combat: SagaMelee, seat: str, command: Any
) -> Decision:
    if combat["step"] != "close_ranks" or command.type != "CLOSE_RANKS":
        return Rejection("wrong_step", "The defender first decides whether to close ranks.")
    if seat != combat["defender_seat_id"]:
        return Rejection("defender_only", "Only the charged unit can close ranks.")
    close = bool(command.payload["close"])
    updated: SagaMelee = {
        **combat,
        "step": "abilities",
        "next_seat_id": combat["attacker_seat_id"],
        "closed_ranks": close,
    }
    if close:
        # Discard half the attack dice, rounded up, before the cap of 16 (p.26; R18).
        defender = _unit(state, combat["target_unit_id"])
        derived = derive_loadout(pack, defender["loadout_id"])
        natural = attack_dice(len(defender["figures"]), derived.melee_aggression)
        pool = min(MAX_MELEE_POOL, natural - math.ceil(natural / 2))
        side: SagaMeleeSide = {
            **combat["defender"],
            "starting_pool": pool,
            "attack_dice": pool,
            "save_on": 4,
        }
        updated = {**updated, "defender": side}
    payload = {"seat_id": seat, "close": close, "combat": updated}
    return Plan((DomainEvent("RANKS_DECIDED", payload, seat),))


def _next_roll(combat: SagaMelee) -> tuple[DrawRequest, ...]:
    """The next missing roll, in order: attacker attack, defender attack, then defences."""
    a, d = combat["attacker"], combat["defender"]
    for role, side, kind, count in (
        ("attacker", a, "attack", a["attack_dice"]),
        ("defender", d, "attack", d["attack_dice"]),
        ("attacker", a, "defence", (d["hits"] or 0) + a["defence_bonus"]),
        ("defender", d, "defence", (a["hits"] or 0) + d["defence_bonus"]),
    ):
        done = side["hits"] is not None if kind == "attack" else side["cancelled"] is not None
        if not done and count > 0:
            return (DrawRequest(f"melee.{kind}.{role}", 6, count),)
    return ()


def _apply_roll(combat: SagaMelee, role: str, kind: str, values: list[int]) -> SagaMelee:
    side = combat[role]  # type: ignore[literal-required]
    other = combat["defender" if role == "attacker" else "attacker"]
    if kind == "attack":
        penalty = 1 if side["exhausted"] else 0
        hits = sum(1 for v in values if max(1, v - penalty) >= other["armour"])
        return {**combat, role: {**side, "attack_rolls": values, "hits": hits}}  # type: ignore[misc]
    suffered = other["hits"] or 0
    cancelled = min(suffered, sum(1 for v in values if v >= side["save_on"]))
    return {**combat, role: {**side, "defence_rolls": values, "cancelled": cancelled}}  # type: ignore[misc]


def _settle_skipped(combat: SagaMelee) -> SagaMelee:
    """Record rolls that needed no dice (zero attack dice, or nothing to defend)."""
    for role in ("attacker", "defender"):
        side = combat[role]  # type: ignore[literal-required]
        if side["hits"] is None and side["attack_dice"] == 0:
            combat = {**combat, role: {**side, "hits": 0}}  # type: ignore[misc]
    attacks_done = all(combat[r]["hits"] is not None for r in ("attacker", "defender"))  # type: ignore[literal-required]
    if attacks_done:
        for role, other in (("attacker", "defender"), ("defender", "attacker")):
            side = combat[role]  # type: ignore[literal-required]
            suffered = combat[other]["hits"] or 0  # type: ignore[literal-required]
            if side["cancelled"] is None and suffered + side["defence_bonus"] == 0:
                combat = {**combat, role: {**side, "cancelled": 0}}  # type: ignore[misc]
    return combat


def resume_melee(pack: Pack, state: SagaState) -> Decision | None:
    if state.pending_draw is None or not state.pending_draw[0].startswith("melee."):
        return None
    combat = cast(SagaMelee, state.combat)
    _, kind, role = state.pending_draw[0].split(".")
    updated = _settle_skipped(_apply_roll(combat, role, kind, list(state.pending_draw[1])))
    rolled = DomainEvent(
        "MELEE_ROLLED",
        {"side": role, "kind": kind, "values": list(state.pending_draw[1]), "combat": updated},
    )
    draws = _next_roll(updated)
    if draws:
        return Plan((rolled,), draws=draws)
    return Plan((rolled, *_casualties(pack, replace(state, combat=updated, pending_draw=None), {})))


def _suffered(combat: SagaMelee, role: str) -> int:
    other = combat["defender" if role == "attacker" else "attacker"]
    side = combat[role]  # type: ignore[literal-required]
    return max(0, (other["hits"] or 0) - (side["cancelled"] or 0))


def _casualties(pack: Pack, state: SagaState, lost: dict[str, list[Circle]]) -> list[DomainEvent]:
    """Casualty steps, defender first; then the end of the melee. ``lost`` keeps the last
    positions of units removed entirely, for the fatigue of friends within S."""
    combat = cast(SagaMelee, state.combat)
    events: list[DomainEvent] = []
    for role in ("defender", "attacker"):
        side = combat[role]  # type: ignore[literal-required]
        if side["casualties"] is not None:
            continue
        unit = _unit(state, side["unit_id"])
        incoming = _suffered(combat, role)
        # Resilience and Bodyguards act on the full incoming count, before it is capped (P11.2).
        offered = prevention(pack, state, unit, incoming)
        count = incoming if offered else min(len(unit["figures"]), incoming)
        side = {**side, "casualties": count, "prevention": offered}
        combat = {**combat, role: side}  # type: ignore[misc]
        if offered is not None or 0 < count < len(unit["figures"]):
            enemy = _unit(
                state, combat["attacker" if role == "defender" else "defender"]["unit_id"]
            )
            size = min(len(unit["figures"]), count)
            side = {**side, "suggested_casualty_ids": suggest_losses(unit, enemy, size)}
            combat = {**combat, role: side, "step": "casualties", "next_seat_id": side["seat_id"]}  # type: ignore[misc]
            payload = {
                "seat_id": side["seat_id"],
                "unit_id": unit["id"],
                "count": count,
                "combat": combat,
            }
            return [*events, DomainEvent("CASUALTIES_REQUIRED", payload)]
        if count:
            ids = [f["id"] for f in unit["figures"]]
            lost = {**lost, unit["id"]: [_circle(f) for f in unit["figures"]]}
            combat = {**combat, role: {**side, "removed_ids": ids}}  # type: ignore[misc]
            events.append(
                DomainEvent(
                    "CASUALTIES_REMOVED",
                    {"unit_id": unit["id"], "figure_ids": ids, "cause": "melee"},
                )
            )
            state = _without(state, unit["id"], ids)
        state = replace(state, combat=combat)
    return events + _end(pack, replace(state, combat=combat), lost)


def _without(state: SagaState, unit_id: str, ids: list[str]) -> SagaState:
    gone = set(ids)
    units = tuple(
        cast(SagaUnit, {**u, "figures": [f for f in u["figures"] if f["id"] not in gone]})
        if u["id"] == unit_id
        else u
        for u in state.units
    )
    return replace(state, units=units)


def suggest_losses(unit: SagaUnit, enemy: SagaUnit, count: int) -> list[str]:
    """Losses that keep the chain and a figure in contact: figures out of contact first, furthest
    from the enemy first."""
    foes = [_circle(f) for f in enemy["figures"]]
    remaining = list(unit["figures"])
    chosen: list[str] = []
    for _ in range(count):

        def score(figure: Any) -> tuple[bool, float]:
            c = _circle(figure)
            # With the enemy already wiped out there is no contact to keep: any chain-keeping loss.
            far = min((math.dist((c.x, c.y), (g.x, g.y)) for g in foes), default=0.0)
            return (not any(near(c, g) for g in foes), far)

        keeps = [
            f
            for f in remaining
            if connected([_circle(g) for g in remaining if g is not f], BANDS["VS"])
        ]
        contact_kept = [
            f
            for f in keeps
            if any(near(_circle(g), h) for g in remaining if g is not f for h in foes)
        ]
        pick = max(contact_kept or keeps or remaining, key=score)
        chosen.append(pick["id"])
        remaining = [f for f in remaining if f is not pick]
    return chosen


def _remove(pack: Pack, state: SagaState, combat: SagaMelee, seat: str, payload: Any) -> Decision:
    if combat["step"] != "casualties" or seat != combat["next_seat_id"]:
        return Rejection("not_your_opportunity", "It is not your casualty step.")
    role = "attacker" if seat == combat["attacker_seat_id"] else "defender"
    side = combat[role]  # type: ignore[literal-required]
    unit = _unit(state, side["unit_id"])
    enemy = _unit(state, combat["defender" if role == "attacker" else "attacker"]["unit_id"])
    resolved = resolve(pack, state, unit, side["casualties"] or 0, side["prevention"], payload)
    if isinstance(resolved, Rejection):
        return resolved
    prevented, resilience_cancelled, losses = resolved
    ids = list(payload["figure_ids"])
    own = {f["id"] for f in unit["figures"]}
    if len(set(ids)) != len(ids) or not set(ids) <= own or len(ids) != losses:
        return Rejection(
            "invalid_casualties",
            f"Choose exactly {losses} different figures of your unit.",
        )
    remaining = [f for f in unit["figures"] if f["id"] not in ids]
    if remaining and not connected([_circle(f) for f in remaining], BANDS["VS"]):
        return Rejection(
            "invalid_casualties", "Those losses would break the unit's chain; choose others."
        )
    suggested = side["suggested_casualty_ids"][:losses]
    suggestion_keeps = any(
        near(_circle(f), _circle(g))
        for f in unit["figures"]
        if f["id"] not in suggested
        for g in enemy["figures"]
    )
    if (
        remaining
        and suggestion_keeps
        and not any(near(_circle(f), _circle(g)) for f in remaining for g in enemy["figures"])
    ):
        return Rejection(
            "invalid_casualties", "Keep at least one figure in contact with the enemy."
        )
    combat = {
        **combat,
        role: {  # type: ignore[misc]
            **side,
            "removed_ids": ids,
            "prevention": None,
            "resilience_cancelled": resilience_cancelled,
            "bodyguard_ids": list(payload.get("bodyguard_ids", [])),
        },
        "step": "abilities",
        "next_seat_id": None,
    }
    events = list(prevented)
    if ids:
        events.append(
            DomainEvent(
                "CASUALTIES_REMOVED",
                {"unit_id": unit["id"], "figure_ids": ids, "cause": "melee"},
                seat,
            )
        )
    # A unit wiped out here still needs its last positions for its friends' fatigue.
    lost = {} if remaining else {unit["id"]: [_circle(f) for f in unit["figures"]]}
    after = replace(_without(apply(state, prevented), unit["id"], ids), combat=combat)
    return Plan((*events, *_casualties(pack, after, lost)))


def _end(pack: Pack, state: SagaState, lost: dict[str, list[Circle]]) -> list[DomainEvent]:
    """Step 6 outcome and destruction, step 7 fatigue, then the withdrawal (pp.28-29)."""
    combat = cast(SagaMelee, state.combat)
    attacker = _unit(state, combat["attacker_unit_id"])
    defender = _unit(state, combat["target_unit_id"])
    lost_a, lost_d = len(combat["attacker"]["removed_ids"]), len(combat["defender"]["removed_ids"])
    gone_a, gone_d = not attacker["figures"], not defender["figures"]
    if gone_a and gone_d:
        outcome = "draw"
    elif gone_d:
        outcome = "attacker"
    elif gone_a:
        outcome = "defender"
    else:
        outcome = "attacker" if lost_d > lost_a else "defender" if lost_a > lost_d else "draw"
    events: list[DomainEvent] = []
    fatigue = {u["id"]: u["fatigue"] for u in state.units}

    def tire(unit_id: str, reason: str) -> None:
        if fatigue[unit_id] < EXHAUSTION:
            fatigue[unit_id] += 1
            events.append(
                DomainEvent(
                    "FATIGUE_CHANGED",
                    {"unit_id": unit_id, "fatigue": fatigue[unit_id], "reason": reason},
                )
            )

    destroyed = []
    for unit in (defender, attacker):
        if unit["figures"]:
            continue
        destroyed.append(unit["id"])
        events.append(
            DomainEvent("UNIT_DESTROYED", {"unit_id": unit["id"], "seat_id": unit["seat_id"]})
        )
        original = lost.get(unit["id"], [])
        for friend in state.units:
            if (
                friend["seat_id"] == unit["seat_id"]
                and friend["id"] != unit["id"]
                and friend["figures"]
            ):
                if any(
                    within(_circle(f), g, BANDS["S"]) for f in friend["figures"] for g in original
                ):
                    tire(friend["id"], "unit_destroyed")
    for unit in (attacker, defender):
        if unit["figures"]:
            tire(unit["id"], "melee")
    withdrawn = None
    if not destroyed:
        loser = attacker if outcome in ("defender", "draw") else defender
        protected = combat["defender_cover"] == "solid" or combat["closed_ranks"]
        if protected and len(attacker["figures"]) <= len(defender["figures"]):
            loser = attacker
        winner = defender if loser is attacker else attacker
        moved = withdrawal(pack, state, loser, winner)
        if moved is not None:
            withdrawn, figures = moved
            events.append(DomainEvent("UNIT_WITHDREW", {"unit_id": withdrawn, "figures": figures}))
    result: SagaMeleeResult = {
        "kind": "melee",
        "attacker_unit_id": attacker["id"],
        "target_unit_id": defender["id"],
        "attacker": _side_result(combat["attacker"]),
        "defender": _side_result(combat["defender"]),
        "outcome": outcome,  # type: ignore[typeddict-item]
        "destroyed_unit_ids": destroyed,
        "withdrawn_unit_id": withdrawn,
    }
    events.append(DomainEvent("COMBAT_ENDED", {"result": result}))
    events.append(
        DomainEvent("ACTIVATION_RESOLVED", {"unit_id": attacker["id"], "action": "charge"})
    )
    return events


def _side_result(side: SagaMeleeSide) -> Any:
    return {
        "attack_rolls": side["attack_rolls"],
        "hits": side["hits"] or 0,
        "defence_rolls": side["defence_rolls"],
        "cancelled": side["cancelled"] or 0,
        "casualty_ids": side["removed_ids"],
        "resilience_cancelled": side["resilience_cancelled"],
        "bodyguard_ids": side["bodyguard_ids"],
    }


# Withdrawal.


def _translate(unit: SagaUnit, dx: float, dy: float) -> list[Circle]:
    return [
        Circle(round(f["x_q"] + dx), round(f["y_q"] + dy), f["radius_q"]) for f in unit["figures"]
    ]


def _withdraw_ok(unit: SagaUnit, ends: list[Circle], foe: SagaUnit, others: list[Obstacle]) -> bool:
    foes = [_circle(f) for f in foe["figures"]]
    for start, end in zip((_circle(f) for f in unit["figures"]), ends, strict=True):
        if not wholly_inside(end, 0, 0, TABLE_WIDTH, TABLE_DEPTH):
            return False
        if any(near(end, g) for g in foes):
            return False
        a, b = (start.x, start.y), (end.x, end.y)
        for obstacle in others:
            if any(o in foes for o in obstacle.figures):
                continue
            for o in obstacle.figures:
                if point_segment_distance2((o.x, o.y), a, b) < (start.r + o.r) ** 2 or near(end, o):
                    return False
            for p, q in gap_pairs(obstacle):
                if segment_distance2(a, b, (p.x, p.y), (q.x, q.y)) < (start.r + p.r) ** 2:
                    return False
    return True


def withdrawal(
    pack: Pack, state: SagaState, unit: SagaUnit, foe: SagaUnit
) -> tuple[str, list[Any]] | None:
    """Withdraw ``unit`` S directly away from ``foe`` (p.28); failing that the foe steps back."""
    foes = [_circle(f) for f in foe["figures"]]
    if not foes or not unit["figures"]:
        return None

    def attempt(mover: SagaUnit, enemy: SagaUnit, distances: list[float]) -> list[Circle] | None:
        enemy_figures = [_circle(f) for f in enemy["figures"]]
        first = max(
            mover["figures"],
            key=lambda f: min(math.dist((f["x_q"], f["y_q"]), (g.x, g.y)) for g in enemy_figures),
        )
        closest = min(
            enemy_figures, key=lambda g: math.dist((first["x_q"], first["y_q"]), (g.x, g.y))
        )
        dx, dy = first["x_q"] - closest.x, first["y_q"] - closest.y
        norm = math.hypot(dx, dy) or 1.0
        others = obstacles(pack, state.units, mover)
        for distance in distances:
            for degrees in (0, 15, -15, 30, -30, 45, -45, 60, -60, 75, -75, 90, -90):
                angle = math.radians(degrees)
                ux = (dx * math.cos(angle) - dy * math.sin(angle)) / norm
                uy = (dx * math.sin(angle) + dy * math.cos(angle)) / norm
                ends = _translate(mover, ux * distance, uy * distance)
                if _withdraw_ok(mover, ends, enemy, others):
                    return ends
        return None

    s = BANDS["S"]
    ends = attempt(unit, foe, [s, s * 0.75, s * 0.5, s * 0.25, s * 0.125])
    mover = unit
    if ends is None:
        mover = foe
        ends = attempt(foe, unit, [CONTACT_TOLERANCE + 1 + step * 25 for step in range(s // 25)])
    if ends is None:
        return None
    figures = [
        {"id": f["id"], "x_q": e.x, "y_q": e.y} for f, e in zip(mover["figures"], ends, strict=True)
    ]
    return mover["id"], figures
