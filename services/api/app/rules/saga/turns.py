"""SAGA turns: pregame dice, Orders, Activation, and fatigue (MVP M3; R08-R10, R12-R14).

Every seat owns exactly eight identified SAGA dice. Each die is ``available`` (neither thrown nor
on the board), ``inactive`` (rolled this Orders phase but not placed), or ``placed`` on a battle
board ability. Spent dice return to ``available``.

MVP simplifications, recorded in ``rules-roadmap/mvp-plan.md``:
- No Orders/Reaction or Activation/Reaction windows and no opponent fatigue use: the generic
  board has no reaction abilities, and fatigue cancellation/reduction belongs to P08.1.
- Warlord special rules (Determination, We Obey, ...) are not applied yet (P11).
- Activations are move, rest, or a free manoeuvre. Charges and shooting come with combat (M5).
- The Clash turn limit and the turn-start defeat check come with the end of game (M6).
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from app.engine import Decision, DomainEvent, DrawRequest, Plan, Rejection
from app.geometry import Circle
from app.protocol_generated import SagaDie, SagaUnit
from app.rules.packs import saga_dice
from app.rules.packs.models import BoardAbility, Pack
from app.rules.saga.deployment import BANDS
from app.rules.saga.movement import circles, manoeuvre_problem, movement_problem, obstacles
from app.rules.saga.melee import charge_problem, start_melee, suggest_charge
from app.rules.saga.scoring import TURN_LIMIT, game_over
from app.rules.saga.shooting import start_shooting
from app.rules.saga.terrain import end_fatigue

if TYPE_CHECKING:
    from app.rules.saga import SagaState

EXHAUSTION = 3
PREGAME_DICE = 3
ROLL_PURPOSE = "saga.orders"
POOL_PURPOSE = "saga.activation_pool"

TURN_COMMANDS = frozenset(
    {
        "ROLL_SAGA_DICE",
        "PLACE_SAGA_DIE",
        "PLACE_SAGA_DICE",
        "TRIGGER_ORDERS_ABILITY",
        "END_ORDERS",
        "ACTIVATE_UNIT",
        "MOVE_UNIT",
        "CHARGE_UNIT",
        "RESPOND_TO_ACTIVATION",
        "END_TURN",
    }
)
TURN_EVENTS = frozenset(
    {
        "TURN_STARTED",
        "TURN_STEP_CHANGED",
        "SAGA_DICE_RECLAIMED",
        "SAGA_DICE_ROLLED",
        "SAGA_DIE_PLACED",
        "ORDERS_ABILITY_TRIGGERED",
        "ORDERS_ENDED",
        "UNIT_ACTIVATED",
        "UNIT_MOVED",
        "FATIGUE_CHANGED",
        "ACTIVATION_RESOLVED",
        "CHARGE_DECLARED",
        "UNIT_CHARGED",
        "ACTIVATION_RESPONSE_OFFERED",
        "ACTIVATION_ACCEPTED",
        "ACTIVATION_REDUCED",
        "ACTIVATION_CANCELLED",
    }
)
STEP_OF_COMMAND = {
    "ROLL_SAGA_DICE": "roll",
    "PLACE_SAGA_DIE": "orders",
    "PLACE_SAGA_DICE": "orders",
    "TRIGGER_ORDERS_ABILITY": "orders",
    "END_ORDERS": "orders",
    "ACTIVATE_UNIT": "activation",
    "MOVE_UNIT": "activation",
    "CHARGE_UNIT": "activation",
    "RESPOND_TO_ACTIVATION": "activation",
    "END_TURN": "activation",
}
STEP_NAMES = {"roll": "the start of Orders", "orders": "Orders", "activation": "Activation"}


def die_number(die_id: str) -> int:
    return int(die_id.rsplit("/", 1)[-1])


def initial_dice(seat_ids: tuple[str, ...], count: int) -> tuple[SagaDie, ...]:
    return tuple(
        {
            "id": f"{seat}/die/{n}",
            "seat_id": seat,
            "state": "available",
            "value": None,
            "ability_id": None,
        }
        for seat in seat_ids
        for n in range(1, count + 1)
    )


def generated_dice(pack: Pack, units: tuple[SagaUnit, ...], seat_id: str) -> int:
    """SAGA dice a warband generates from its units on the table, never more than eight."""
    profiles = {p.id: p for p in pack.profiles}
    total = sum(
        saga_dice(profiles[u["profile_id"]], len(u["figures"]))
        for u in units
        if u["seat_id"] == seat_id
    )
    return min(total, pack.battle_board.dice_count)


def turn_started(pack: Pack, state: SagaState, number: int, seat_id: str) -> DomainEvent:
    to_roll = PREGAME_DICE if number == 0 else generated_dice(pack, state.units, seat_id)
    return DomainEvent(
        "TURN_STARTED", {"turn": number, "seat_id": seat_id, "dice_to_roll": to_roll}
    )


def next_turn(pack: Pack, state: SagaState, number: int, seat_id: str) -> list[DomainEvent]:
    """Start a player turn, unless the game ends first: after six turns each, or when the warband
    about to play generates no SAGA dice (its opponent wins; p.49)."""
    if number > TURN_LIMIT:
        return game_over(pack, state, "turn_limit", None)
    if generated_dice(pack, state.units, seat_id) == 0:
        other = next(s for s in state.seat_ids if s != seat_id)
        return game_over(pack, state, "no_saga_dice", other)
    return [turn_started(pack, state, number, seat_id)]


def second_seat(state: SagaState) -> str:
    return next(s for s in state.seat_ids if s != state.first_seat_id)


def _ability(pack: Pack, ability_id: str | None) -> BoardAbility | None:
    return next((a for a in pack.battle_board.abilities if a.id == ability_id), None)


def _own_die(state: SagaState, seat: str, die_id: str, wanted: str) -> SagaDie | None:
    die = next((d for d in state.dice if d["id"] == die_id), None)
    if die is None or die["seat_id"] != seat or die["state"] != wanted:
        return None
    return die


def _available(state: SagaState, seat: str) -> list[str]:
    ids = [d["id"] for d in state.dice if d["seat_id"] == seat and d["state"] == "available"]
    return sorted(ids, key=die_number)


def decide_turn(pack: Pack, state: SagaState, command: Any) -> Decision:
    if state.phase not in ("pregame", "battle"):
        return Rejection("wrong_phase", "This command is only available once the battle starts.")
    seat = command.actor_player_id
    if command.type == "RESPOND_TO_ACTIVATION":
        return _respond(pack, state, seat, command.payload)
    if seat != state.turn_seat_id:
        return Rejection("not_your_turn", "It is the other seat's turn.")
    if state.pending_response is not None:
        return Rejection(
            "awaiting_response", "Your opponent may first spend that unit's fatigue against it."
        )
    step = STEP_OF_COMMAND[command.type]
    if state.turn_step != step:
        return Rejection("wrong_step", f"That is only possible during {STEP_NAMES[step]}.")
    if state.combat is not None:
        return Rejection("combat_pending", "Finish the combat first.")
    if command.type == "MOVE_UNIT":
        return _move_unit(pack, state, seat, command.payload)
    if command.type == "CHARGE_UNIT":
        return _charge_unit(pack, state, seat, command.payload)
    if state.pending_activation is not None:
        return Rejection("activation_pending", "Finish moving the activated unit first.")
    handlers = {
        "ROLL_SAGA_DICE": _roll,
        "PLACE_SAGA_DIE": _place,
        "PLACE_SAGA_DICE": _place_many,
        "TRIGGER_ORDERS_ABILITY": _trigger,
        "END_ORDERS": _end_orders,
        "ACTIVATE_UNIT": _activate,
        "END_TURN": _end_turn,
    }
    return handlers[command.type](pack, state, seat, command.payload)


def _roll(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    reclaim = list(payload.get("reclaim_die_ids", []))
    if len(set(reclaim)) != len(reclaim):
        return Rejection("invalid_die", "Each die can only be taken back once.")
    if any(_own_die(state, seat, die_id, "placed") is None for die_id in reclaim):
        return Rejection("invalid_die", "Only dice on your battle board can be taken back.")
    count = min(state.dice_to_roll, len(_available(state, seat)) + len(reclaim))
    events = []
    if reclaim:
        events.append(
            DomainEvent(
                "SAGA_DICE_RECLAIMED",
                {"seat_id": seat, "die_ids": sorted(reclaim, key=die_number)},
                seat,
            )
        )
    if count == 0:
        source = "pregame" if state.phase == "pregame" else "orders"
        events.append(
            DomainEvent("SAGA_DICE_ROLLED", {"seat_id": seat, "source": source, "dice": []})
        )
        events.append(DomainEvent("TURN_STEP_CHANGED", {"step": "orders"}))
        return Plan(tuple(events))
    return Plan(tuple(events), draws=(DrawRequest(ROLL_PURPOSE, 6, count),))


def _placed(pack: Pack, state: SagaState, seat: str, placement: Any) -> DomainEvent | Rejection:
    die = _own_die(state, seat, placement["die_id"], "inactive")
    if die is None:
        return Rejection("invalid_die", "Only dice you rolled this Orders phase can be placed.")
    ability = _ability(pack, placement["ability_id"])
    if ability is None:
        return Rejection("unknown_ability", "That ability is not on your battle board.")
    assert die["value"] is not None
    if not ability.payable_with((pack.battle_board.face(die["value"]),)):
        return Rejection("wrong_face", f"Die {die_number(die['id'])} cannot pay for {ability.name}.")
    return DomainEvent(
        "SAGA_DIE_PLACED", {"seat_id": seat, "die_id": die["id"], "ability_id": ability.id}, seat
    )


def _place(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    placed = _placed(pack, state, seat, payload)
    return placed if isinstance(placed, Rejection) else Plan((placed,))


def _place_many(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    """A confirmed placement draft: every die is placed, or none is."""
    placements = list(payload["placements"])
    ids = [p["die_id"] for p in placements]
    if len(set(ids)) != len(ids):
        return Rejection("invalid_die", "Each die can only be placed once.")
    events = []
    for placement in placements:
        placed = _placed(pack, state, seat, placement)
        if isinstance(placed, Rejection):
            return placed
        events.append(placed)
    return Plan(tuple(events))


def _trigger(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    if state.phase == "pregame":
        return Rejection("no_trigger_in_pregame", "Pregame dice cannot trigger abilities.")
    die = _own_die(state, seat, payload["die_id"], "placed")
    ability = _ability(pack, die["ability_id"]) if die else None
    if die is None or ability is None or "orders" not in ability.timings:
        return Rejection("invalid_die", "Choose a die on one of your Orders abilities.")
    if ability.effect != "roll_available_dice" or ability.dice is None:
        return Rejection("unsupported_ability", f"{ability.name} cannot be triggered yet.")
    event = DomainEvent(
        "ORDERS_ABILITY_TRIGGERED",
        {"seat_id": seat, "die_id": die["id"], "ability_id": ability.id},
        seat,
    )
    # The spent die returns to the available dice first, so it can be among those rolled.
    count = min(ability.dice, len(_available(state, seat)) + 1)
    return Plan((event,), draws=(DrawRequest(POOL_PURPOSE, 6, count),))


def _end_orders(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    inactive = sorted(
        (d["id"] for d in state.dice if d["seat_id"] == seat and d["state"] == "inactive"),
        key=die_number,
    )
    if state.phase == "pregame":
        if inactive:
            return Rejection(
                "dice_unplaced", "Place all three pregame dice on your battle board first."
            )
        assert state.first_seat_id is not None
        return Plan(
            (
                DomainEvent("ORDERS_ENDED", {"seat_id": seat, "returned_die_ids": []}, seat),
                DomainEvent("PHASE_CHANGED", {"phase": "battle"}),
                *next_turn(pack, state, 1, state.first_seat_id),
            )
        )
    return Plan(
        (
            DomainEvent("ORDERS_ENDED", {"seat_id": seat, "returned_die_ids": inactive}, seat),
            DomainEvent("TURN_STEP_CHANGED", {"step": "activation"}),
        )
    )


def _activate(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    unit = next((u for u in state.units if u["id"] == payload["unit_id"]), None)
    if unit is None or unit["seat_id"] != seat:
        return Rejection("invalid_unit", "Choose one of your units on the battlefield.")
    action = payload["action"]
    die_id = payload.get("die_id")
    grant = payload.get("grant")
    ability: BoardAbility | None = None
    if action == "manoeuvre":
        if die_id is not None or grant is not None:
            return Rejection("invalid_die", "A manoeuvre is a free activation; it costs no die.")
    elif grant is not None:
        if die_id is not None:
            return Rejection("invalid_grant", "A free activation spends no die.")
        problem = _grant_problem(pack, state, unit, grant)
        if problem:
            return Rejection("invalid_grant", problem)
    else:
        die = _own_die(state, seat, die_id, "placed") if die_id is not None else None
        ability = _ability(pack, die["ability_id"]) if die else None
        if (
            ability is None
            or "activation" not in ability.timings
            or ability.effect != "activate_unit"
        ):
            return Rejection("invalid_die", "Choose a die on one of your Activation abilities.")
        troop_class = next(p.troop_class for p in pack.profiles if p.id == unit["profile_id"])
        if troop_class not in ability.troop_classes:
            return Rejection("wrong_ability", f"{ability.name} cannot activate this unit.")
    if unit["fatigue"] >= EXHAUSTION and action != "rest":
        return Rejection("exhausted", "An exhausted unit can only be activated to rest.")
    if action in ("rest", "manoeuvre") and unit["activations_this_turn"] > 0:
        return Rejection(
            "already_activated",
            f"A unit can only {action} as its first activation of the turn.",
        )
    started: DomainEvent | Rejection | None = None
    target_id = payload.get("target_unit_id")
    if action == "charge":
        started = _declare_charge(pack, state, unit, target_id)
        if isinstance(started, Rejection):
            return started
    if action == "shoot":
        started = start_shooting(pack, state, unit, payload.get("target_unit_id"))
        if isinstance(started, Rejection):
            return started
    if action == "manoeuvre":
        problem = manoeuvre_problem(
            circles(unit), obstacles(pack, state.units, unit), state.terrain
        )
        if problem:
            return Rejection("manoeuvre_blocked", problem)
    events = [
        DomainEvent(
            "UNIT_ACTIVATED",
            {
                "seat_id": seat,
                "unit_id": unit["id"],
                "action": action,
                "die_id": die_id,
                "ability_id": ability.id if ability else None,
                "grant": dict(grant) if grant is not None else None,
            },
            seat,
        )
    ]
    # The opponent may spend the unit's fatigue: two to cancel any activation, one to limit a move
    # or charge to S (pp.31-32). The window only opens when one of those is affordable.
    can_cancel = unit["fatigue"] >= 2
    can_reduce = unit["fatigue"] >= 1 and action in ("move", "manoeuvre", "charge")
    if can_cancel or can_reduce:
        if action == "charge" and isinstance(started, DomainEvent):
            events.append(started)  # the target and suggested placement are already declared
        response = {
            "unit_id": unit["id"],
            "action": action,
            "target_unit_id": target_id if action in ("charge", "shoot") else None,
            "can_cancel": can_cancel,
            "can_reduce": can_reduce,
        }
        events.append(DomainEvent("ACTIVATION_RESPONSE_OFFERED", {"response": response}, seat))
        return Plan(tuple(events))
    return Plan((*events, *_proceed(unit, action, started)))


def special_rules(pack: Pack, unit: SagaUnit) -> tuple[str, ...]:
    return next(p.special_rule_ids for p in pack.profiles if p.id == unit["profile_id"])


def within(a: SagaUnit, b: SagaUnit, distance: int) -> bool:
    """Some figure of ``a`` is within ``distance`` of some figure of ``b``, base edge to edge."""
    return any(
        (f["x_q"] - g["x_q"]) ** 2 + (f["y_q"] - g["y_q"]) ** 2
        <= (distance + f["radius_q"] + g["radius_q"]) ** 2
        for f in a["figures"]
        for g in b["figures"]
    )


RULE_NAMES = {"determination": "Determination", "we_obey": "We Obey"}


def _grant_problem(pack: Pack, state: SagaState, unit: SagaUnit, grant: Any) -> str | None:
    """Why a free activation from a special rule is not available (pp.36, 44), or None."""
    rule = grant["rule_id"]
    name = RULE_NAMES[rule]
    source = next((u for u in state.units if u["id"] == grant["source_unit_id"]), None)
    if source is None or source["seat_id"] != unit["seat_id"]:
        return f"Choose one of your units with {name}."
    if rule not in special_rules(pack, source):
        return f"That unit does not have {name}."
    if (source["id"], rule) in state.grants_used:
        return f"{name} can only be used once per turn."
    if rule == "determination" and source["id"] != unit["id"]:
        return "Determination only activates the unit that has it."
    if rule == "we_obey":
        if source["id"] == unit["id"]:
            return "We Obey activates another friendly unit (I05)."
        if source["fatigue"] >= EXHAUSTION:
            return "An exhausted unit cannot use We Obey."
        if not within(source, unit, BANDS["S"]):
            return "We Obey only reaches a friendly unit within S."
    return None


def _proceed(unit: SagaUnit, action: str, started: Any) -> list[DomainEvent]:
    """What follows an activation that was not cancelled."""
    events: list[DomainEvent] = []
    if isinstance(started, DomainEvent):
        events.append(started)
    if action == "rest":
        if unit["fatigue"] > 0:
            events.append(_fatigue(unit, unit["fatigue"] - 1, "rest"))
        events.append(DomainEvent("ACTIVATION_RESOLVED", {"unit_id": unit["id"], "action": "rest"}))
    return events


def _respond(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    pending = state.pending_response
    if pending is None:
        return Rejection("no_response_pending", "There is no activation to respond to.")
    if seat == state.turn_seat_id:
        return Rejection("opponent_only", "Only the opponent can spend this unit's fatigue.")
    unit = next(u for u in state.units if u["id"] == pending["unit_id"])
    action, choice = pending["action"], payload["response"]
    if choice == "cancel":
        if not pending["can_cancel"]:
            return Rejection("not_enough_fatigue", "Cancelling needs two of the unit's fatigue.")
        return Plan(
            (
                _fatigue(unit, unit["fatigue"] - 2, "used_by_enemy"),
                DomainEvent(
                    "ACTIVATION_CANCELLED",
                    {"unit_id": unit["id"], "action": action, "reason": "fatigue"},
                    seat,
                ),
            )
        )
    if choice == "reduce":
        if not pending["can_reduce"]:
            return Rejection("cannot_reduce", "Only a move or charge can be limited to S.")
        events = [
            _fatigue(unit, unit["fatigue"] - 1, "used_by_enemy"),
            DomainEvent("ACTIVATION_REDUCED", {"unit_id": unit["id"]}, seat),
        ]
        if action == "charge":
            redeclared = _declare_charge(pack, state, unit, pending["target_unit_id"], reduced=True)
            if isinstance(redeclared, Rejection):
                # A charge that can no longer reach its target is cancelled (p.21).
                events.append(
                    DomainEvent(
                        "ACTIVATION_CANCELLED",
                        {"unit_id": unit["id"], "action": action, "reason": "out_of_reach"},
                    )
                )
            else:
                events.append(redeclared)
        return Plan(tuple(events))
    started: DomainEvent | Rejection | None = None
    if action == "shoot":
        started = start_shooting(pack, state, unit, pending["target_unit_id"])
        if isinstance(started, Rejection):  # nothing changed since the activation
            raise RuntimeError(started.message)
    accepted = DomainEvent("ACTIVATION_ACCEPTED", {"unit_id": unit["id"]}, seat)
    return Plan((accepted, *_proceed(unit, action, started)))


def _declare_charge(
    pack: Pack, state: SagaState, unit: SagaUnit, target_id: Any, reduced: bool = False
) -> DomainEvent | Rejection:
    target = next((u for u in state.units if u["id"] == target_id), None)
    if target is None or target["seat_id"] == unit["seat_id"]:
        return Rejection("invalid_target", "Choose an enemy unit to charge.")
    mounted = "horse" in next(i for i in pack.loadouts if i.id == unit["loadout_id"]).equipment_ids

    def suggest(enemy: SagaUnit) -> list[Any] | None:
        others = [
            o for o in obstacles(pack, state.units, unit) if set(o.figures) != set(circles(enemy))
        ]
        return suggest_charge(
            unit["figures"], mounted, circles(enemy), others, state.terrain, reduced
        )

    if "pride" in special_rules(pack, unit) and not _is_hero(pack, target):
        # Pride (p.36): an enemy Hero within reach must be charged instead. "Within range" means
        # a charge on it is possible (rules-coverage R21: a reachable enemy Hero).
        reach = BANDS["S"] if reduced else BANDS["L"] if mounted else BANDS["M"]
        heroes = [
            u
            for u in state.units
            if u["seat_id"] != unit["seat_id"] and _is_hero(pack, u) and within(unit, u, reach)
        ]
        if any(suggest(hero) is not None for hero in heroes):
            return Rejection("pride", "Pride: an enemy Hero is within reach, so charge the Hero.")
    suggestion = suggest(target)
    if suggestion is None:
        return Rejection("charge_impossible", "No figure of the unit can reach the target unit.")
    allowance = max(
        ((int(p["x_q"]) - f["x_q"]) ** 2 + (int(p["y_q"]) - f["y_q"]) ** 2) ** 0.5
        for p in suggestion
        for f in unit["figures"]
        if f["id"] == p["id"]
    )
    return DomainEvent(
        "CHARGE_DECLARED",
        {
            "unit_id": unit["id"],
            "target_unit_id": target["id"],
            "suggested_figures": suggestion,
            "allowance_q": round(allowance),
        },
        unit["seat_id"],
    )


def _is_hero(pack: Pack, unit: SagaUnit) -> bool:
    return next(p.troop_class for p in pack.profiles if p.id == unit["profile_id"]) == "hero"


def _charge_unit(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    if (
        state.pending_activation is None
        or state.pending_activation[1] != "charge"
        or state.pending_charge is None
    ):
        return Rejection("no_activation", "Activate a unit to charge before charging.")
    unit_id = state.pending_activation[0]
    target_id = state.pending_charge[0]
    unit = next(u for u in state.units if u["id"] == unit_id)
    target = next(u for u in state.units if u["id"] == target_id)
    by_id = {f["id"]: f for f in unit["figures"]}
    order = [f["id"] for f in payload["figures"]]
    if len(set(order)) != len(order) or set(order) != set(by_id):
        return Rejection(
            "invalid_move",
            "Give a final position for every figure of the unit once, in move order.",
        )
    starts = [
        Circle(by_id[f["id"]]["x_q"], by_id[f["id"]]["y_q"], by_id[f["id"]]["radius_q"])
        for f in payload["figures"]
    ]
    ends = [
        Circle(f["x_q"], f["y_q"], s.r) for f, s in zip(payload["figures"], starts, strict=True)
    ]
    mounted = "horse" in next(i for i in pack.loadouts if i.id == unit["loadout_id"]).equipment_ids
    others = [
        o for o in obstacles(pack, state.units, unit) if set(o.figures) != set(circles(target))
    ]
    problem = charge_problem(
        starts, ends, mounted, circles(target), others, state.terrain, state.pending_reduced
    )
    if problem:
        return Rejection("invalid_charge", problem)
    figures = [{"id": f["id"], "x_q": f["x_q"], "y_q": f["y_q"]} for f in payload["figures"]]
    events = [
        DomainEvent(
            "UNIT_CHARGED",
            {"unit_id": unit_id, "target_unit_id": target_id, "figures": figures},
            seat,
        )
    ]
    # Repeated-activation and terrain fatigue come before the melee (pp.30, 35, 39).
    causes = ["repeated_activation"] if unit["move_charge_shoot_this_turn"] > 0 else []
    fatigue = unit["fatigue"]
    for cause in [*causes, *end_fatigue(ends, mounted, state.terrain)]:
        if fatigue < EXHAUSTION:
            fatigue += 1
            events.append(_fatigue(unit, fatigue, cause))
    moved = {
        **unit,
        "figures": [{**by_id[f["id"]], "x_q": f["x_q"], "y_q": f["y_q"]} for f in figures],
    }
    combat = start_melee(pack, moved, fatigue, target, state.terrain)  # type: ignore[arg-type]
    events.append(DomainEvent("MELEE_STARTED", {"combat": combat}))
    return Plan(tuple(events))


def _move_unit(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    if state.pending_activation is None:
        return Rejection("no_activation", "Activate a unit to move before moving it.")
    unit_id, action = state.pending_activation
    if action == "charge":
        return Rejection("charge_pending", "Confirm the charge placement first.")
    unit = next(u for u in state.units if u["id"] == unit_id)
    targets = {f["id"]: f for f in payload["figures"]}
    if len(targets) != len(payload["figures"]) or set(targets) != {
        f["id"] for f in unit["figures"]
    }:
        return Rejection("invalid_move", "Give a final position for every figure of the unit once.")
    turning = {v["id"]: v for v in payload.get("vias", [])}
    if len(turning) != len(payload.get("vias", [])) or not set(turning) <= set(targets):
        return Rejection("invalid_move", "Give at most one turning point per figure of the unit.")
    starts = circles(unit)
    ends = [
        Circle(targets[f["id"]]["x_q"], targets[f["id"]]["y_q"], f["radius_q"])
        for f in unit["figures"]
    ]
    vias: list[Circle | None] = [
        Circle(turning[f["id"]]["x_q"], turning[f["id"]]["y_q"], f["radius_q"])
        if f["id"] in turning
        else None
        for f in unit["figures"]
    ]
    loadout = next(item for item in pack.loadouts if item.id == unit["loadout_id"])
    mounted = "horse" in loadout.equipment_ids
    problem = movement_problem(
        starts,
        ends,
        mounted,
        obstacles(pack, state.units, unit),
        terrain=state.terrain,
        manoeuvre=action == "manoeuvre",
        reduced=state.pending_reduced,
        vias=vias,
    )
    if problem:
        return Rejection("invalid_move", problem)
    figures = [{"id": f["id"], "x_q": e.x, "y_q": e.y} for f, e in zip(unit["figures"], ends)]
    turns = [
        {"id": f["id"], "x_q": v.x, "y_q": v.y}
        for f, v in zip(unit["figures"], vias)
        if v is not None
    ]
    events = [
        DomainEvent("UNIT_MOVED", {"unit_id": unit_id, "figures": figures, "vias": turns}, seat)
    ]
    # Fatigue follows every move/charge/shoot activation after the unit's first one this turn,
    # then each terrain cause at the end of the move. An exhausted unit ignores further fatigue.
    causes = ["repeated_activation"] if unit["move_charge_shoot_this_turn"] > 0 else []
    fatigue = unit["fatigue"]
    for cause in [*causes, *end_fatigue(ends, mounted, state.terrain)]:
        if fatigue < EXHAUSTION:
            fatigue += 1
            events.append(_fatigue(unit, fatigue, cause))
    events.append(DomainEvent("ACTIVATION_RESOLVED", {"unit_id": unit_id, "action": action}))
    return Plan(tuple(events))


def _end_turn(pack: Pack, state: SagaState, seat: str, payload: Any) -> Decision:
    other = next(s for s in state.seat_ids if s != seat)
    return Plan(tuple(next_turn(pack, state, state.turn_number + 1, other)))


def _fatigue(unit: SagaUnit, fatigue: int, reason: str) -> DomainEvent:
    return DomainEvent(
        "FATIGUE_CHANGED", {"unit_id": unit["id"], "fatigue": fatigue, "reason": reason}
    )


def resume_turn(state: SagaState) -> Decision | None:
    """Bind recorded SAGA dice values to the lowest-numbered available dice of the active seat."""
    if state.pending_draw is None or not state.pending_draw[0].startswith("saga."):
        return None
    purpose, values = state.pending_draw
    seat = state.turn_seat_id
    assert seat is not None
    free = _available(state, seat)
    dice = [{"id": die_id, "value": value} for die_id, value in zip(free, values, strict=False)]
    if purpose == POOL_PURPOSE:
        source = "activation_pool"
    else:
        source = "pregame" if state.phase == "pregame" else "orders"
    events = [DomainEvent("SAGA_DICE_ROLLED", {"seat_id": seat, "source": source, "dice": dice})]
    if purpose == ROLL_PURPOSE:
        events.append(DomainEvent("TURN_STEP_CHANGED", {"step": "orders"}))
    return Plan(tuple(events))


def _update_dice(state: SagaState, changes: dict[str, SagaDie]) -> tuple[SagaDie, ...]:
    return tuple(changes.get(d["id"], d) for d in state.dice)


def _update_unit(state: SagaState, unit_id: str, **fields: Any) -> tuple[SagaUnit, ...]:
    return tuple(cast(SagaUnit, {**u, **fields}) if u["id"] == unit_id else u for u in state.units)


def reduce_turn(state: SagaState, event: DomainEvent) -> SagaState:
    p = event.payload
    if event.type == "TURN_STARTED":
        # Activation histories restart for both warbands; fatigue and placed dice persist.
        reset = tuple(
            cast(SagaUnit, {**u, "activations_this_turn": 0, "move_charge_shoot_this_turn": 0})
            for u in state.units
        )
        return replace(
            state,
            turn_number=p["turn"],
            turn_seat_id=p["seat_id"],
            turn_step="roll",
            dice_to_roll=p["dice_to_roll"],
            pending_activation=None,
            pending_response=None,
            pending_reduced=False,
            grants_used=(),
            units=reset,
        )
    if event.type == "TURN_STEP_CHANGED":
        return replace(state, turn_step=p["step"])
    if event.type == "SAGA_DICE_RECLAIMED":
        changes: dict[str, SagaDie] = {
            d["id"]: {**d, "state": "available", "value": None, "ability_id": None}
            for d in state.dice
            if d["id"] in p["die_ids"]
        }
        return replace(state, dice=_update_dice(state, changes))
    if event.type == "SAGA_DICE_ROLLED":
        values = {entry["id"]: entry["value"] for entry in p["dice"]}
        changes = {
            d["id"]: {**d, "state": "inactive", "value": values[d["id"]], "ability_id": None}
            for d in state.dice
            if d["id"] in values
        }
        return replace(state, dice=_update_dice(state, changes), pending_draw=None)
    if event.type == "SAGA_DIE_PLACED":
        changes = {
            d["id"]: {**d, "state": "placed", "ability_id": p["ability_id"]}
            for d in state.dice
            if d["id"] == p["die_id"]
        }
        return replace(state, dice=_update_dice(state, changes))
    if event.type in ("ORDERS_ABILITY_TRIGGERED", "UNIT_ACTIVATED", "ORDERS_ENDED"):
        spent = p["returned_die_ids"] if event.type == "ORDERS_ENDED" else [p["die_id"]]
        changes = {
            d["id"]: {**d, "state": "available", "value": None, "ability_id": None}
            for d in state.dice
            if d["id"] in spent
        }
        state = replace(state, dice=_update_dice(state, changes))
        if event.type == "UNIT_ACTIVATED" and p["action"] in ("move", "manoeuvre"):
            state = replace(state, pending_activation=(p["unit_id"], p["action"]))
        if event.type == "UNIT_ACTIVATED" and p.get("grant"):
            # Spent even if the activation is then cancelled (p.31).
            used = (p["grant"]["source_unit_id"], p["grant"]["rule_id"])
            state = replace(state, grants_used=(*state.grants_used, used))
        return state
    if event.type == "ACTIVATION_RESPONSE_OFFERED":
        return replace(state, pending_response=dict(p["response"]))
    if event.type == "ACTIVATION_ACCEPTED":
        return replace(state, pending_response=None)
    if event.type == "ACTIVATION_REDUCED":
        return replace(state, pending_response=None, pending_reduced=True)
    if event.type == "ACTIVATION_CANCELLED":
        # Not resolved: no activation is counted and no repeat fatigue follows (p.31).
        return replace(
            state,
            pending_response=None,
            pending_activation=None,
            pending_charge=None,
            pending_reduced=False,
        )
    if event.type == "CHARGE_DECLARED":
        suggested = tuple(p["suggested_figures"])
        return replace(
            state,
            pending_activation=(p["unit_id"], "charge"),
            pending_charge=(p["target_unit_id"], suggested),
        )
    if event.type == "UNIT_CHARGED":
        targets = {f["id"]: f for f in p["figures"]}
        unit = next(u for u in state.units if u["id"] == p["unit_id"])
        figures = [
            {**f, "x_q": targets[f["id"]]["x_q"], "y_q": targets[f["id"]]["y_q"]}
            for f in unit["figures"]
        ]
        units = _update_unit(state, p["unit_id"], figures=figures)
        return replace(
            state, units=units, pending_activation=None, pending_charge=None, pending_reduced=False
        )
    if event.type == "UNIT_MOVED":
        targets = {f["id"]: f for f in p["figures"]}
        unit = next(u for u in state.units if u["id"] == p["unit_id"])
        figures = [
            {**f, "x_q": targets[f["id"]]["x_q"], "y_q": targets[f["id"]]["y_q"]}
            for f in unit["figures"]
        ]
        return replace(state, units=_update_unit(state, p["unit_id"], figures=figures))
    if event.type == "FATIGUE_CHANGED":
        return replace(state, units=_update_unit(state, p["unit_id"], fatigue=p["fatigue"]))
    if event.type == "ACTIVATION_RESOLVED":
        unit = next(u for u in state.units if u["id"] == p["unit_id"])
        counted = 1 if p["action"] in ("move", "manoeuvre", "shoot", "charge") else 0
        units = _update_unit(
            state,
            p["unit_id"],
            activations_this_turn=unit["activations_this_turn"] + 1,
            move_charge_shoot_this_turn=unit["move_charge_shoot_this_turn"] + counted,
        )
        return replace(state, units=units, pending_activation=None, pending_reduced=False)
    raise ValueError(f"SAGA turn rules cannot apply {event.type}.")
