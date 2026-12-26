"""Shooting (MVP M5a; R16, R17, R20; pp.22-25, 30-32, 35).

Steps: assemble the pool from figures with range and sight; alternate Saga abilities and fatigue
from the attacker until both pass in a row; roll attacks against shooting Armour; roll defence;
the defender removes casualties; then destruction fatigue and repeated-activation fatigue.

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- Sight uses the line between base centres. It is blocked by every base except the shooting
  unit's and the chosen target figure, by the space between figures of any third unit (the convex
  hull of its figures' centres, with no distance threshold), and by passing through high terrain.
- The generic board's only combat ability is Combat Bonus; there are no rerolls or modifiers.
- The defender chooses casualties; any choice that keeps the unit's VS chain is legal.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from app.engine import Decision, DomainEvent, DrawRequest, Plan, Rejection
from app.geometry import (
    Circle,
    Point,
    connected,
    convex_hull,
    crosses_twice,
    fits_within,
    segment_crosses_polygon,
    segment_overlaps,
    within,
)
from app.protocol_generated import SagaCombat, SagaCombatResult, SagaTerrainPiece, SagaUnit
from app.rules.packs import attack_dice, derive_loadout
from app.rules.packs.models import Pack
from app.rules.saga.deployment import BANDS
from app.rules.saga.prevention import apply, prevention, resolve
from app.rules.saga.terrain import TERRAIN_TYPES

if TYPE_CHECKING:
    from app.rules.saga import SagaState

MAX_STARTING_POOL = 8
ATTACK_PURPOSE = "combat.attack"
DEFENCE_PURPOSE = "combat.defence"
EXHAUSTION = 3

COMBAT_COMMANDS = frozenset(
    {
        "TRIGGER_COMBAT_ABILITY",
        "USE_ENEMY_FATIGUE",
        "PASS_COMBAT",
        "REMOVE_CASUALTIES",
        "CLOSE_RANKS",
    }
)
COMBAT_EVENTS = frozenset(
    {
        "SHOOTING_STARTED",
        "COMBAT_ABILITY_TRIGGERED",
        "COMBAT_FATIGUE_USED",
        "COMBAT_PASSED",
        "ATTACK_ROLLED",
        "DEFENCE_ROLLED",
        "CASUALTIES_REMOVED",
        "UNIT_DESTROYED",
        "COMBAT_ENDED",
    }
)


def _circle(figure: Any) -> Circle:
    return Circle(figure["x_q"], figure["y_q"], figure["radius_q"])


def _centre(figure: Any) -> Point:
    return (figure["x_q"], figure["y_q"])


def mounted(pack: Pack, unit: SagaUnit) -> bool:
    return "horse" in derive_loadout(pack, unit["loadout_id"]).equipment_ids


def can_see(
    shooter: Any,
    target: Any,
    attacker: SagaUnit,
    defender: SagaUnit,
    units: tuple[SagaUnit, ...],
    terrain: tuple[SagaTerrainPiece, ...],
) -> bool:
    """Sight from one shooting figure to one target figure (p.22)."""
    a, b = _centre(shooter), _centre(target)
    for unit in units:
        if unit["id"] == attacker["id"]:
            continue
        for figure in unit["figures"]:
            if figure["id"] != target["id"] and segment_overlaps(a, b, _circle(figure)):
                return False
        if unit["id"] != defender["id"] and len(unit["figures"]) > 1:
            hull = convex_hull([_centre(f) for f in unit["figures"]])
            if segment_crosses_polygon(a, b, hull):
                return False
    for piece in terrain:
        if TERRAIN_TYPES[piece["type_id"]].height == "high" and crosses_twice(
            a, b, Circle(piece["x_q"], piece["y_q"], piece["radius_q"])
        ):
            return False
    return True


def shooters(pack: Pack, state: SagaState, attacker: SagaUnit, defender: SagaUnit) -> list[str]:
    """Figures of ``attacker`` with range and sight to at least one figure of ``defender``."""
    derived = derive_loadout(pack, attacker["loadout_id"])
    if derived.ranged_range is None:
        return []
    reach = BANDS[derived.ranged_range]
    able = []
    for shooter in attacker["figures"]:
        for target in defender["figures"]:
            if within(_circle(shooter), _circle(target), reach) and can_see(
                shooter, target, attacker, defender, state.units, state.terrain
            ):
                able.append(shooter["id"])
                break
    return able


def cover(pack: Pack, unit: SagaUnit, terrain: tuple[SagaTerrainPiece, ...]) -> str:
    """Cover only counts when every base is wholly inside covering terrain (p.25)."""
    if mounted(pack, unit):
        return "none"  # Horses never benefit from cover (p.39).
    levels = []
    for figure in unit["figures"]:
        held = {
            TERRAIN_TYPES[piece["type_id"]].cover
            for piece in terrain
            if fits_within(
                Circle(piece["x_q"], piece["y_q"], piece["radius_q"]),
                _circle(figure),
                piece["radius_q"],
            )
        }
        levels.append("solid" if "solid" in held else "light" if "light" in held else "none")
    if not levels or "none" in levels:
        return "none"
    return "solid" if all(level == "solid" for level in levels) else "light"


def armour_for(base: int, bonus: int, level: str) -> int:
    solid = 1 if level == "solid" else 0
    return max(2, min(6, base + bonus + solid))


def start_shooting(
    pack: Pack, state: SagaState, attacker: SagaUnit, target_id: Any
) -> DomainEvent | Rejection:
    derived = derive_loadout(pack, attacker["loadout_id"])
    if derived.ranged_range is None:
        return Rejection("cannot_shoot", "This unit has no ranged weapons.")
    defender = next((u for u in state.units if u["id"] == target_id), None)
    if defender is None or defender["seat_id"] == attacker["seat_id"]:
        return Rejection("invalid_target", "Choose an enemy unit as the target.")
    able = shooters(pack, state, attacker, defender)
    if not able:
        return Rejection(
            "no_line_of_sight", "No figure of the unit has the target in range and in sight."
        )
    pool = min(MAX_STARTING_POOL, attack_dice(len(able), derived.shooting_aggression))
    level = cover(pack, defender, state.terrain)
    base = derive_loadout(pack, defender["loadout_id"]).shooting_armour
    combat: SagaCombat = {
        "kind": "shooting",
        "attacker_unit_id": attacker["id"],
        "target_unit_id": defender["id"],
        "attacker_seat_id": attacker["seat_id"],
        "defender_seat_id": defender["seat_id"],
        "shooter_ids": able,
        "step": "abilities",
        "next_seat_id": attacker["seat_id"],
        "passes": 0,
        "starting_pool": pool,
        "attack_dice": pool,
        "defence_bonus": 0,
        "base_armour": base,
        "armour": armour_for(base, 0, level),
        "cover": level,  # type: ignore[typeddict-item]
        "save_on": 3 if level != "none" else 4,
        "attack_rolls": [],
        "hits": None,
        "defence_rolls": [],
        "cancelled": None,
        "casualties": None,
        "suggested_casualty_ids": [],
        "prevention": None,
        "resilience_cancelled": 0,
        "bodyguard_ids": [],
    }
    return DomainEvent("SHOOTING_STARTED", {"combat": combat}, attacker["seat_id"])


def _unit(state: SagaState, unit_id: str) -> SagaUnit:
    return next(u for u in state.units if u["id"] == unit_id)


def _after_opportunity(combat: SagaCombat, seat: str, passed: bool) -> SagaCombat:
    other = (
        combat["defender_seat_id"]
        if seat == combat["attacker_seat_id"]
        else combat["attacker_seat_id"]
    )
    return {**combat, "next_seat_id": other, "passes": combat["passes"] + 1 if passed else 0}


def decide_combat(pack: Pack, state: SagaState, command: Any) -> Decision:
    if state.combat is None:
        return Rejection("no_combat", "There is no combat to take part in.")
    combat = cast(SagaCombat, state.combat)
    seat = command.actor_player_id
    if command.type == "CLOSE_RANKS":
        return Rejection(
            "wrong_step", "Close ranks is only possible when charged, never against shooting."
        )
    if command.type == "REMOVE_CASUALTIES":
        return _remove_casualties(pack, state, combat, seat, command.payload)
    if combat["step"] != "abilities":
        return Rejection("wrong_step", "The combat is past its Saga ability step.")
    if seat != combat["next_seat_id"]:
        return Rejection("not_your_opportunity", "It is the other player's opportunity.")
    attacking = seat == combat["attacker_seat_id"]
    if command.type == "PASS_COMBAT":
        updated = _after_opportunity(combat, seat, passed=True)
        events = [DomainEvent("COMBAT_PASSED", {"seat_id": seat, "combat": updated}, seat)]
        if updated["passes"] >= 2:
            return Plan(
                tuple(events), draws=(DrawRequest(ATTACK_PURPOSE, 6, combat["attack_dice"]),)
            )
        return Plan(tuple(events))
    if command.type == "USE_ENEMY_FATIGUE":
        if attacking:
            return Rejection("defender_only", "Only the defender can use the shooters' fatigue.")
        shooter = _unit(state, combat["attacker_unit_id"])
        if shooter["fatigue"] == 0:
            return Rejection("no_fatigue", "The shooting unit has no fatigue to use.")
        bonus = combat["armour"] - armour_for(combat["base_armour"], 0, combat["cover"])
        updated = {
            **_after_opportunity(combat, seat, passed=False),
            "armour": armour_for(combat["base_armour"], bonus + 1, combat["cover"]),
        }
        return Plan(
            (
                DomainEvent(
                    "COMBAT_FATIGUE_USED",
                    {"seat_id": seat, "unit_id": shooter["id"], "combat": updated},
                    seat,
                ),
                DomainEvent(
                    "FATIGUE_CHANGED",
                    {
                        "unit_id": shooter["id"],
                        "fatigue": shooter["fatigue"] - 1,
                        "reason": "used_by_enemy",
                    },
                ),
            )
        )
    die = next((d for d in state.dice if d["id"] == command.payload["die_id"]), None)
    ability = next(
        (a for a in pack.battle_board.abilities if die and a.id == die["ability_id"]), None
    )
    timing = "shooting" if attacking else "shooting_reaction"
    if die is None or die["seat_id"] != seat or die["state"] != "placed" or ability is None:
        return Rejection("invalid_die", "Choose a die on one of your Saga abilities.")
    if timing not in ability.timings or ability.effect != "combat_dice":
        return Rejection("wrong_timing", f"{ability.name} cannot be used here.")
    assert die["value"] is not None and ability.dice is not None
    rare = pack.battle_board.face(die["value"]) == "rare"
    dice = ability.rare_dice if rare and ability.rare_dice else ability.dice
    updated = _after_opportunity(combat, seat, passed=False)
    if attacking:
        updated = {
            **updated,
            "attack_dice": min(2 * combat["starting_pool"], combat["attack_dice"] + dice),
        }
    else:
        updated = {**updated, "defence_bonus": combat["defence_bonus"] + dice}
    payload = {
        "seat_id": seat,
        "die_id": die["id"],
        "ability_id": ability.id,
        "dice": dice,
        "combat": updated,
    }
    return Plan((DomainEvent("COMBAT_ABILITY_TRIGGERED", payload, seat),))


def resume_combat(pack: Pack, state: SagaState) -> Decision | None:
    if state.pending_draw is None or state.combat is None:
        return None
    purpose, values = state.pending_draw
    combat = cast(SagaCombat, state.combat)
    if purpose == ATTACK_PURPOSE:
        hits = sum(1 for v in values if v >= combat["armour"])
        updated: SagaCombat = {**combat, "attack_rolls": list(values), "hits": hits}
        rolled = DomainEvent(
            "ATTACK_ROLLED", {"values": list(values), "hits": hits, "combat": updated}
        )
        defence = hits + combat["defence_bonus"]
        if defence == 0:
            return Plan((rolled, *_defended(pack, replace(state, combat=updated), [])))
        return Plan((rolled,), draws=(DrawRequest(DEFENCE_PURPOSE, 6, defence),))
    if purpose == DEFENCE_PURPOSE:
        return Plan(tuple(_defended(pack, state, list(values))))
    return None


def _defended(pack: Pack, state: SagaState, values: list[int]) -> list[DomainEvent]:
    combat = cast(SagaCombat, state.combat)
    assert combat is not None and combat["hits"] is not None
    cancelled = min(combat["hits"], sum(1 for v in values if v >= combat["save_on"]))
    target = _unit(state, combat["target_unit_id"])
    incoming = combat["hits"] - cancelled
    # Resilience and Bodyguards act on the full incoming count, before it is capped (P11.2).
    offered = prevention(pack, state, target, incoming)
    casualties = incoming if offered else min(len(target["figures"]), incoming)
    updated: SagaCombat = {
        **combat,
        "defence_rolls": values,
        "cancelled": cancelled,
        "casualties": casualties,
        "next_seat_id": None,
    }
    choose = offered is not None or 0 < casualties < len(target["figures"])
    if choose:
        # The defender chooses which figures fall; the projection suggests a legal choice.
        size = min(len(target["figures"]), casualties)
        updated = {
            **updated,
            "step": "casualties",
            "next_seat_id": combat["defender_seat_id"],
            "suggested_casualty_ids": suggest_casualties(state, target, size),
            "prevention": offered,
        }
    rolled = DomainEvent(
        "DEFENCE_ROLLED", {"values": values, "cancelled": cancelled, "combat": updated}
    )
    if choose:
        return [rolled]
    removed = [f["id"] for f in target["figures"]] if casualties else []
    return [rolled, *_finish(pack, replace(state, combat=updated), removed)]


def suggest_casualties(state: SagaState, target: SagaUnit, count: int) -> list[str]:
    """Remove the figures furthest from the shooters, never breaking the unit's VS chain."""
    combat = cast(SagaCombat, state.combat)
    assert combat is not None
    attacker = _unit(state, combat["attacker_unit_id"])
    shooting = [_circle(f) for f in attacker["figures"]]
    remaining = list(target["figures"])
    chosen: list[str] = []
    for _ in range(count):

        def distance(figure: Any) -> int:
            c = _circle(figure)
            return min((c.x - s.x) ** 2 + (c.y - s.y) ** 2 for s in shooting)

        keeps = [
            f
            for f in remaining
            if connected([_circle(g) for g in remaining if g is not f], BANDS["VS"])
        ]
        pick = max(keeps or remaining, key=distance)
        chosen.append(pick["id"])
        remaining = [f for f in remaining if f is not pick]
    return chosen


def _remove_casualties(
    pack: Pack, state: SagaState, combat: SagaCombat, seat: str, payload: Any
) -> Decision:
    if combat["step"] != "casualties":
        return Rejection("wrong_step", "There are no casualties to remove yet.")
    if seat != combat["defender_seat_id"]:
        return Rejection("defender_only", "The defender chooses their casualties.")
    target = _unit(state, combat["target_unit_id"])
    count = combat["casualties"] or 0
    resolved = resolve(pack, state, target, count, combat["prevention"], payload)
    if isinstance(resolved, Rejection):
        return resolved
    prevented, resilience_cancelled, losses = resolved
    ids = list(payload["figure_ids"])
    own = {f["id"] for f in target["figures"]}
    if len(set(ids)) != len(ids) or not set(ids) <= own or len(ids) != losses:
        return Rejection(
            "invalid_casualties",
            f"Choose exactly {losses} different figures of the target unit.",
        )
    remaining = [_circle(f) for f in target["figures"] if f["id"] not in ids]
    if remaining and not connected(remaining, BANDS["VS"]):
        return Rejection(
            "invalid_casualties", "Those losses would break the unit's chain; choose others."
        )
    chosen: SagaCombat = {
        **combat,
        "prevention": None,
        "resilience_cancelled": resilience_cancelled,
        "bodyguard_ids": list(payload.get("bodyguard_ids", [])),
    }
    after = replace(apply(state, prevented), combat=chosen)
    return Plan((*prevented, *_finish(pack, after, ids)))


def _finish(pack: Pack, state: SagaState, removed: list[str]) -> list[DomainEvent]:
    combat = cast(SagaCombat, state.combat)
    assert combat is not None
    target = _unit(state, combat["target_unit_id"])
    attacker = _unit(state, combat["attacker_unit_id"])
    events = []
    destroyed = bool(removed) and len(removed) == len(target["figures"])
    if removed:
        events.append(
            DomainEvent(
                "CASUALTIES_REMOVED",
                {"unit_id": target["id"], "figure_ids": removed, "cause": "shooting"},
            )
        )
    if destroyed:
        events.append(
            DomainEvent("UNIT_DESTROYED", {"unit_id": target["id"], "seat_id": target["seat_id"]})
        )
        # Every friendly unit within S of the destroyed unit's last positions takes a fatigue (p.30).
        lost = [_circle(f) for f in target["figures"]]
        for friend in state.units:
            if friend["seat_id"] != target["seat_id"] or friend["id"] == target["id"]:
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
    result: SagaCombatResult = {
        "kind": "shooting",
        "attacker_unit_id": attacker["id"],
        "target_unit_id": target["id"],
        "attack_rolls": combat["attack_rolls"],
        "armour": combat["armour"],
        "hits": combat["hits"] or 0,
        "defence_rolls": combat["defence_rolls"],
        "save_on": combat["save_on"],
        "cancelled": combat["cancelled"] or 0,
        "casualty_ids": removed,
        "destroyed": destroyed,
        "resilience_cancelled": combat["resilience_cancelled"],
        "bodyguard_ids": combat["bodyguard_ids"],
    }
    events.append(DomainEvent("COMBAT_ENDED", {"result": result}))
    # Shooting after the unit's first move/charge/shoot this turn costs a fatigue afterwards.
    if attacker["move_charge_shoot_this_turn"] > 0 and attacker["fatigue"] < EXHAUSTION:
        events.append(
            DomainEvent(
                "FATIGUE_CHANGED",
                {
                    "unit_id": attacker["id"],
                    "fatigue": attacker["fatigue"] + 1,
                    "reason": "repeated_activation",
                },
            )
        )
    events.append(
        DomainEvent("ACTIVATION_RESOLVED", {"unit_id": attacker["id"], "action": "shoot"})
    )
    return events


def reduce_combat(state: SagaState, event: DomainEvent) -> SagaState:
    p = event.payload
    if event.type in (
        "SHOOTING_STARTED",
        "COMBAT_FATIGUE_USED",
        "COMBAT_PASSED",
        "ATTACK_ROLLED",
        "DEFENCE_ROLLED",
        "MELEE_STARTED",
        "RANKS_DECIDED",
        "MELEE_ROLLED",
        "CASUALTIES_REQUIRED",
    ):
        rolled = event.type in ("ATTACK_ROLLED", "DEFENCE_ROLLED", "MELEE_ROLLED")
        cleared = None if rolled else state.pending_draw
        return replace(state, combat=cast(SagaCombat, p["combat"]), pending_draw=cleared)
    if event.type == "COMBAT_ABILITY_TRIGGERED":
        dice = tuple(
            {**d, "state": "available", "value": None, "ability_id": None}
            if d["id"] == p["die_id"]
            else d
            for d in state.dice
        )
        return replace(state, combat=cast(SagaCombat, p["combat"]), dice=dice)  # type: ignore[arg-type]
    if event.type == "CASUALTIES_REMOVED":
        gone = set(p["figure_ids"])
        units = tuple(
            cast(SagaUnit, {**u, "figures": [f for f in u["figures"] if f["id"] not in gone]})
            if u["id"] == p["unit_id"]
            else u
            for u in state.units
        )
        return replace(state, units=units)
    if event.type == "UNIT_WITHDREW":
        targets = {f["id"]: f for f in p["figures"]}
        units = tuple(
            cast(
                SagaUnit,
                {
                    **u,
                    "figures": [
                        {**f, "x_q": targets[f["id"]]["x_q"], "y_q": targets[f["id"]]["y_q"]}
                        for f in u["figures"]
                    ],
                },
            )
            if u["id"] == p["unit_id"]
            else u
            for u in state.units
        )
        return replace(state, units=units)
    if event.type == "UNIT_DESTROYED":
        return replace(state, units=tuple(u for u in state.units if u["id"] != p["unit_id"]))
    if event.type == "COMBAT_ENDED":
        return replace(state, combat=None, last_combat=cast(SagaCombatResult, p["result"]))
    raise ValueError(f"SAGA combat rules cannot apply {event.type}.")
