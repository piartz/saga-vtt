"""MVP M3: pregame dice, Orders, Activation, movement, fatigue, and turn order (R08-R14)."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_deployment import BUNDLES, PACK, Engine, answer, deploy, place_terrain, play, refused

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, Command, Duplicate, InMemoryEventStore, Plan
from app.geometry import Circle
from app.rules.saga import GameConfig, SagaRules, project, saga_engine
from app.rules.saga.deployment import BANDS
from app.rules.saga.movement import Obstacle, manoeuvre_problem, movement_problem
from app.rules.saga.turns import generated_dice

FOOT, HORSE = 125, 200


class DiceRng:
    """Scripted d6 results (1..6), queued by each test right before the roll that uses them."""

    def __init__(self, *results: int) -> None:
        self.queue = list(results)

    def push(self, *results: int) -> None:
        self.queue.extend(results)

    def randbelow(self, n: int) -> int:
        assert self.queue, "No scripted result left."
        value = self.queue.pop(0)
        assert 1 <= value <= n
        return value - 1


def battle_engine(
    first: str = "seat-1",
    store: InMemoryEventStore | None = None,
    terrain: list[tuple[str, int, int]] | None = None,
) -> tuple[Engine, DiceRng]:
    """Two deployed 4-point warbands (four units each), ready for the pregame dice."""
    rng = DiceRng(6, 2) if first == "seat-1" else DiceRng(2, 6)
    engine = saga_engine("turns", GameConfig(points=4), rng=rng, store=store)
    for seat in ("seat-1", "seat-2"):
        engine.execute(Command("CLAIM_SEAT", "connection", {"seat_id": seat}))
    for seat in ("seat-1", "seat-2"):
        play(engine, "SUBMIT_RECRUITMENT", {"bundles": BUNDLES, "exchange": None}, seat)
    play(engine, "ROLL_FIRST_PLAYER")
    place_terrain(engine, terrain)
    other = "seat-2" if first == "seat-1" else "seat-1"
    assert isinstance(play(engine, "DECLARE_UNIT_COUNT", {"units": 4}, first), Accepted)
    for loadout, size, x in (("warlord-foot", 1, 800), ("hearthguards-foot", 8, 2500)):
        assert isinstance(deploy(engine, loadout, size, x, first), Accepted)
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, first), Accepted)
    for index, (loadout, size) in enumerate(
        [
            ("warlord-horse", 1),
            ("hearthguards-horse", 8),
            ("warriors-foot", 12),
            ("warriors-foot", 4),
        ]
    ):
        assert isinstance(deploy(engine, loadout, size, 800 + index * 2400, other), Accepted)
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, other), Accepted)
    for loadout, size, x in (("warriors-foot", 8, 4200), ("warriors-foot", 8, 5900)):
        assert isinstance(deploy(engine, loadout, size, x, first), Accepted)
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, first), Accepted)
    return engine, rng


def die(engine: Engine, seat: str, number: int) -> dict[str, Any]:
    return next(d for d in engine.state.rules.dice if d["id"] == f"{seat}/die/{number}")


def unit(engine: Engine, seat: str, profile: str) -> dict[str, Any]:
    return next(
        u for u in engine.state.rules.units if u["seat_id"] == seat and u["profile_id"] == profile
    )


def finish_pregame(engine: Engine, rng: DiceRng) -> None:
    """The second seat rolls three dice and places them all."""
    seat = engine.state.rules.turn_seat_id
    assert seat is not None
    rng.push(1, 4, 6)
    assert isinstance(play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, seat), Accepted)
    for number, ability in ((1, "activate_warriors"), (2, "activate_levies"), (3, "combat_bonus")):
        die_id = f"{seat}/die/{number}"
        payload = {"die_id": die_id, "ability_id": ability}
        assert isinstance(play(engine, "PLACE_SAGA_DIE", payload, seat), Accepted)
    assert isinstance(play(engine, "END_ORDERS", {}, seat), Accepted)


def moved(figures: list[dict[str, Any]], dx: int = 0, dy: int = 0) -> list[dict[str, int]]:
    return [{"id": f["id"], "x_q": f["x_q"] + dx, "y_q": f["y_q"] + dy} for f in figures]


def test_pregame_second_player_places_three_dice_without_triggering() -> None:
    engine, rng = battle_engine()
    state = engine.state.rules
    assert (state.phase, state.turn_number, state.turn_seat_id, state.turn_step) == (
        "pregame",
        0,
        "seat-2",
        "roll",
    )
    refused(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, "not_your_turn", "seat-1")
    place = {"die_id": "seat-2/die/1", "ability_id": "activate_warriors"}
    refused(engine, "PLACE_SAGA_DIE", place, "wrong_step", "seat-2")
    rng.push(1, 4, 6)
    assert isinstance(play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, "seat-2"), Accepted)
    assert [die(engine, "seat-2", n)["value"] for n in (1, 2, 3)] == [1, 4, 6]
    assert die(engine, "seat-2", 4)["state"] == "available"
    refused(
        engine,
        "PLACE_SAGA_DIE",
        {"die_id": "seat-2/die/1", "ability_id": "activate_levies"},
        "wrong_face",
        "seat-2",
    )
    pool = {"die_id": "seat-2/die/3", "ability_id": "activation_pool"}
    assert isinstance(play(engine, "PLACE_SAGA_DIE", pool, "seat-2"), Accepted)
    refused(
        engine,
        "TRIGGER_ORDERS_ABILITY",
        {"die_id": "seat-2/die/3"},
        "no_trigger_in_pregame",
        "seat-2",
    )
    refused(engine, "END_ORDERS", {}, "dice_unplaced", "seat-2")
    for number, ability in ((1, "activate_warriors"), (2, "activate_hero_or_hearthguards")):
        payload = {"die_id": f"seat-2/die/{number}", "ability_id": ability}
        assert isinstance(play(engine, "PLACE_SAGA_DIE", payload, "seat-2"), Accepted)
    assert isinstance(play(engine, "END_ORDERS", {}, "seat-2"), Accepted)
    state = engine.state.rules
    assert (state.phase, state.turn_number, state.turn_seat_id, state.turn_step) == (
        "battle",
        1,
        "seat-1",
        "roll",
    )
    # Warlord, Hearthguards, and two Warrior units of eight: four dice.
    assert state.dice_to_roll == 4
    assert [die(engine, "seat-2", n)["state"] for n in (1, 2, 3)] == ["placed"] * 3


@pytest.mark.parametrize(
    ("profile", "figures", "dice"),
    [
        ("warlord", 1, 1),
        ("hearthguards", 1, 1),
        ("warriors", 3, 0),
        ("warriors", 4, 1),
        ("levies", 5, 0),
        ("levies", 6, 1),
    ],
)
def test_generation_thresholds(profile: str, figures: int, dice: int) -> None:
    loadout = {"warlord": "warlord-foot", "hearthguards": "hearthguards-foot"}.get(
        profile, f"{profile}-foot"
    )
    units: Any = (
        {
            "id": "u",
            "seat_id": "seat-1",
            "profile_id": profile,
            "loadout_id": loadout,
            "figures": [{}] * figures,
        },
    )
    assert generated_dice(PACK, units, "seat-1") == dice


def test_no_more_than_eight_dice_are_generated_or_rolled() -> None:
    units: Any = tuple(
        {
            "id": f"u{i}",
            "seat_id": "seat-1",
            "profile_id": "hearthguards",
            "loadout_id": "hearthguards-foot",
            "figures": [{}] * 4,
        }
        for i in range(10)
    )
    assert generated_dice(PACK, units, "seat-1") == 8
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    state = engine.state.rules
    # Only two dice are off the board: the roll is limited by availability, not generation.
    placed = [
        {**d, "state": "placed", "value": 1, "ability_id": "activate_warriors"}
        if d["seat_id"] == "seat-1" and int(d["id"].rsplit("/", 1)[-1]) > 2
        else d
        for d in state.dice
    ]
    plan = SagaRules(PACK).decide(
        replace(state, dice=tuple(placed)),
        Command("ROLL_SAGA_DICE", "seat-1", {"reclaim_die_ids": []}),
    )
    assert isinstance(plan, Plan) and plan.draws[0].count == 2
    reclaim = {"reclaim_die_ids": ["seat-1/die/3", "seat-1/die/4", "seat-1/die/5"]}
    plan = SagaRules(PACK).decide(
        replace(state, dice=tuple(placed)), Command("ROLL_SAGA_DICE", "seat-1", reclaim)
    )
    assert isinstance(plan, Plan) and plan.draws[0].count == 4
    assert plan.events[0].payload["die_ids"] == reclaim["reclaim_die_ids"]


def test_activation_pool_returns_its_die_and_rolls_two_available_dice() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    rng.push(1, 2, 3, 6)
    assert isinstance(play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}), Accepted)
    assert engine.state.rules.turn_step == "orders"
    for number, ability in ((1, "activate_warriors"), (4, "activation_pool")):
        assert isinstance(
            play(
                engine, "PLACE_SAGA_DIE", {"die_id": f"seat-1/die/{number}", "ability_id": ability}
            ),
            Accepted,
        )
    refused(engine, "TRIGGER_ORDERS_ABILITY", {"die_id": "seat-1/die/1"}, "invalid_die")
    rng.push(5, 6)
    assert isinstance(play(engine, "TRIGGER_ORDERS_ABILITY", {"die_id": "seat-1/die/4"}), Accepted)
    # The spent die rejoined the available dice and is the lowest-numbered one rolled again.
    assert [die(engine, "seat-1", n)["value"] for n in (4, 5)] == [5, 6]
    assert [die(engine, "seat-1", n)["state"] for n in (1, 2, 3, 4, 5, 6)] == [
        "placed",
        "inactive",
        "inactive",
        "inactive",
        "inactive",
        "available",
    ]
    refused(
        engine, "ACTIVATE_UNIT", {"unit_id": "x", "action": "rest", "die_id": None}, "wrong_step"
    )
    assert isinstance(play(engine, "END_ORDERS"), Accepted)
    ended = engine.store_events()[-2].event
    assert ended.type == "ORDERS_ENDED"
    assert ended.payload["returned_die_ids"] == [f"seat-1/die/{n}" for n in (2, 3, 4, 5)]
    assert die(engine, "seat-1", 1)["state"] == "placed"
    assert engine.state.rules.turn_step == "activation"
    refused(
        engine,
        "PLACE_SAGA_DIE",
        {"die_id": "seat-1/die/2", "ability_id": "combat_bonus"},
        "wrong_step",
    )


def activation_turn(
    engine: Engine, rng: DiceRng, results: tuple[int, ...], abilities: list[str]
) -> None:
    """Roll ``results`` for the active seat and place them in order on ``abilities``."""
    seat = engine.state.rules.turn_seat_id
    assert seat is not None
    rng.push(*results)
    assert isinstance(play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, seat), Accepted)
    rolled = sorted(
        (d for d in engine.state.rules.dice if d["seat_id"] == seat and d["state"] == "inactive"),
        key=lambda d: int(d["id"].rsplit("/", 1)[-1]),
    )
    for item, ability in zip(rolled, abilities, strict=False):
        payload = {"die_id": item["id"], "ability_id": ability}
        assert isinstance(play(engine, "PLACE_SAGA_DIE", payload, seat), Accepted)
    assert isinstance(play(engine, "END_ORDERS", {}, seat), Accepted)


def placed_on(engine: Engine, seat: str, ability: str) -> str:
    return next(
        d["id"]
        for d in engine.state.rules.dice
        if d["seat_id"] == seat and d["state"] == "placed" and d["ability_id"] == ability
    )


def test_activation_dice_must_match_the_unit_and_moves_resolve_once() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    activation_turn(
        engine,
        rng,
        (1, 4, 4, 6),
        ["activate_warriors", "activate_levies", "activate_hero_or_hearthguards"],
    )
    warlord, warriors = unit(engine, "seat-1", "warlord"), unit(engine, "seat-1", "warriors")
    hearthguards = unit(engine, "seat-1", "hearthguards")
    levies_die = placed_on(engine, "seat-1", "activate_levies")
    refused(
        engine,
        "ACTIVATE_UNIT",
        {"unit_id": warriors["id"], "action": "move", "die_id": levies_die},
        "wrong_ability",
    )
    refused(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": hearthguards["id"],
            "action": "move",
            "die_id": placed_on(engine, "seat-1", "activate_warriors"),
        },
        "wrong_ability",
    )
    refused(
        engine,
        "ACTIVATE_UNIT",
        {"unit_id": warlord["id"], "action": "move", "die_id": "seat-2/die/2"},
        "invalid_die",
    )
    enemy = unit(engine, "seat-2", "warlord")
    refused(
        engine,
        "ACTIVATE_UNIT",
        {"unit_id": enemy["id"], "action": "move", "die_id": levies_die},
        "invalid_unit",
    )
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    activate = {"unit_id": warlord["id"], "action": "move", "die_id": hero_die}
    assert isinstance(play(engine, "ACTIVATE_UNIT", activate), Accepted)
    assert next(d for d in engine.state.rules.dice if d["id"] == hero_die)["state"] == "available"
    assert engine.state.rules.pending_activation == (warlord["id"], "move")
    refused(engine, "END_TURN", {}, "activation_pending")
    refused(
        engine,
        "MOVE_UNIT",
        {"figures": moved(warlord["figures"], dy=BANDS["M"] + 1)},
        "invalid_move",
    )
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=BANDS["M"])}), Accepted
    )
    after = unit(engine, "seat-1", "warlord")
    assert after["figures"][0]["y_q"] == warlord["figures"][0]["y_q"] + BANDS["M"]
    assert (
        after["fatigue"],
        after["activations_this_turn"],
        after["move_charge_shoot_this_turn"],
    ) == (0, 1, 1)
    assert engine.state.rules.pending_activation is None
    refused(engine, "MOVE_UNIT", {"figures": moved(after["figures"])}, "no_activation")


def test_repeated_moves_fatigue_until_exhausted_and_rest_comes_first() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    fatigue = []
    for _ in range(4):
        hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
        warlord = unit(engine, "seat-1", "warlord")
        play(
            engine,
            "ACTIVATE_UNIT",
            {"unit_id": warlord["id"], "action": "move", "die_id": hero_die},
        )
        answer(engine)  # the opponent lets the fatigued Warlord move
        assert isinstance(
            play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)}), Accepted
        )
        fatigue.append(unit(engine, "seat-1", "warlord")["fatigue"])
    assert fatigue == [0, 1, 2, 3]
    assert isinstance(play(engine, "END_TURN"), Accepted)
    # The opponent's turn passes; fatigue persists and activation histories restart.
    assert unit(engine, "seat-1", "warlord")["activations_this_turn"] == 0
    activation_turn(engine, rng, (2, 2, 2, 2), [])
    assert isinstance(play(engine, "END_TURN", {}, "seat-2"), Accepted)
    assert engine.state.rules.turn_number == 3
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 3
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    warlord = unit(engine, "seat-1", "warlord")
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    refused(
        engine,
        "ACTIVATE_UNIT",
        {"unit_id": warlord["id"], "action": "move", "die_id": hero_die},
        "exhausted",
    )
    rest = {"unit_id": warlord["id"], "action": "rest", "die_id": hero_die}
    assert isinstance(play(engine, "ACTIVATE_UNIT", rest), Accepted)
    answer(engine)  # the opponent could cancel the rest with two fatigue, but lets it happen
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 2
    # Rest, then the first move: no repeated-activation fatigue.
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": hero_die})
    answer(engine)
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)}), Accepted
    )
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 2
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    refused(
        engine,
        "ACTIVATE_UNIT",
        {"unit_id": warlord["id"], "action": "rest", "die_id": hero_die},
        "already_activated",
    )
    # Resting without fatigue is legal and changes nothing but the activation history.
    hearthguards = unit(engine, "seat-1", "hearthguards")
    rest = {"unit_id": hearthguards["id"], "action": "rest", "die_id": hero_die}
    assert isinstance(play(engine, "ACTIVATE_UNIT", rest), Accepted)
    assert [e.event.type for e in engine.store_events()[-2:]] == [
        "UNIT_ACTIVATED",
        "ACTIVATION_RESOLVED",
    ]
    assert unit(engine, "seat-1", "hearthguards")["activations_this_turn"] == 1


def test_manoeuvre_is_a_free_first_activation_far_from_the_enemy() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    # Both Warlords stand on x = 800, facing each other; every other enemy is further away.
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    warlord = unit(engine, "seat-1", "warlord")
    refused(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": warlord["id"],
            "action": "manoeuvre",
            "die_id": placed_on(engine, "seat-1", "activate_hero_or_hearthguards"),
        },
        "invalid_die",
    )
    manoeuvre = {"unit_id": warlord["id"], "action": "manoeuvre", "die_id": None}
    assert isinstance(play(engine, "ACTIVATE_UNIT", manoeuvre), Accepted)
    placed = [
        d for d in engine.state.rules.dice if d["seat_id"] == "seat-1" and d["state"] == "placed"
    ]
    assert len(placed) == 4  # free: no die spent
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=BANDS["M"])}), Accepted
    )
    assert unit(engine, "seat-1", "warlord")["move_charge_shoot_this_turn"] == 1
    refused(engine, "ACTIVATE_UNIT", manoeuvre, "already_activated")
    assert isinstance(play(engine, "END_TURN"), Accepted)
    activation_turn(engine, rng, (2, 2, 2, 2), [])
    assert isinstance(play(engine, "END_TURN", {}, "seat-2"), Accepted)
    activation_turn(engine, rng, (1, 1, 1, 1), [])

    warlord = unit(engine, "seat-1", "warlord")
    enemy = unit(engine, "seat-2", "warlord")["figures"][0]
    gap = (
        enemy["y_q"]
        - enemy["radius_q"]
        - (warlord["figures"][0]["y_q"] + warlord["figures"][0]["radius_q"])
    )
    assert BANDS["L"] < gap < BANDS["L"] + BANDS["M"]
    assert isinstance(play(engine, "ACTIVATE_UNIT", manoeuvre), Accepted)
    blocked = gap - BANDS["L"]  # would end exactly L from the enemy Warlord, which is allowed
    too_close = moved(warlord["figures"], dy=blocked + 1)  # one quantum closer than L is not
    refused(engine, "MOVE_UNIT", {"figures": too_close}, "invalid_move")
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=blocked - 1)}), Accepted
    )
    assert isinstance(play(engine, "END_TURN"), Accepted)
    activation_turn(engine, rng, (2, 2, 2, 2), [])
    assert isinstance(play(engine, "END_TURN", {}, "seat-2"), Accepted)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"])
    # Exactly one quantum further than L still allows a manoeuvre.
    assert isinstance(play(engine, "ACTIVATE_UNIT", manoeuvre), Accepted)
    warlord = unit(engine, "seat-1", "warlord")
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dx=100)}), Accepted
    )
    # A paid second move gets closer than L, and costs a fatigue as a repeated activation.
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": hero_die})
    current = unit(engine, "seat-1", "warlord")
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(current["figures"], dy=500)}), Accepted
    )
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 1
    assert engine.state.rules.turn_number == 5


def test_end_turn_alternates_seats_and_keeps_dice_and_fatigue() -> None:
    engine, rng = battle_engine(first="seat-2")
    finish_pregame(engine, rng)
    assert engine.state.rules.turn_seat_id == "seat-2"
    refused(engine, "END_TURN", {}, "not_your_turn", "seat-1")
    refused(engine, "END_TURN", {}, "wrong_step", "seat-2")
    activation_turn(engine, rng, (1, 2, 3, 4), ["combat_bonus"])
    assert isinstance(play(engine, "END_TURN", {}, "seat-2"), Accepted)
    state = engine.state.rules
    assert (state.turn_number, state.turn_seat_id, state.turn_step) == (2, "seat-1", "roll")
    assert die(engine, "seat-2", 1)["state"] == "placed"
    # Seat-1 placed all three pregame dice; five remain available for its four generated dice.
    refused(
        engine,
        "ROLL_SAGA_DICE",
        {"reclaim_die_ids": ["seat-1/die/1", "seat-1/die/1"]},
        "invalid_die",
    )
    refused(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": ["seat-2/die/1"]}, "invalid_die")
    rng.push(6, 6, 6, 6)
    assert isinstance(
        play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": ["seat-1/die/2"]}), Accepted
    )
    assert die(engine, "seat-1", 2)["value"] == 6 and die(engine, "seat-1", 1)["state"] == "placed"


def test_retries_replay_and_every_event_matches_the_schema() -> None:
    store = InMemoryEventStore()
    engine, rng = battle_engine(store=store)
    finish_pregame(engine, rng)
    rng.push(1, 2, 3, 6)
    version = engine.head.state_version
    command = Command("ROLL_SAGA_DICE", "seat-1", {"reclaim_die_ids": []}, "roll-1", version)
    assert isinstance(engine.execute(command), Accepted)
    assert isinstance(engine.execute(command), Duplicate)
    assert rng.queue == []
    rebuilt = saga_engine("turns", GameConfig(points=4), store=store, rng=DiceRng())
    assert project(rebuilt.state.rules) == project(engine.state.rules)
    assert (
        schema_error(
            project(engine.state.rules), PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game"
        )
        is None
    )
    for stored in engine.store_events():
        schema = PROTOCOL_SCHEMA["events"][stored.event.type]["payload"]
        assert schema_error(dict(stored.event.payload), schema, stored.event.type) is None


# Movement geometry, checked directly.


def line(x: int, y: int, count: int, radius: int = FOOT, gap: int = 20) -> tuple[Circle, ...]:
    return tuple(Circle(x + i * (2 * radius + gap), y, radius) for i in range(count))


def test_move_allowance_is_exact_and_mounted_units_move_l() -> None:
    start = [Circle(3000, 3000, FOOT)]
    assert movement_problem(start, [Circle(3000, 3000 + BANDS["M"], FOOT)], False, []) is None
    assert movement_problem(start, [Circle(3000, 3001 + BANDS["M"], FOOT)], False, []) is not None
    horse = [Circle(3000, 3000, HORSE)]
    assert movement_problem(horse, [Circle(3000, 3000 + BANDS["L"], HORSE)], True, []) is None
    assert "further than L" in str(
        movement_problem(horse, [Circle(3000, 3001 + BANDS["L"], HORSE)], True, [])
    )
    assert "leave" in str(
        movement_problem([Circle(200, 3000, FOOT)], [Circle(100, 3000, FOOT)], False, [])
    )


def test_figures_never_cross_other_units_or_touch_enemies() -> None:
    start, end = [Circle(1000, 1000, FOOT)], [Circle(1000, 2400, FOOT)]
    friend = Obstacle((Circle(1000, 1700, FOOT),), enemy=False, mounted=False)
    assert "cross" in str(movement_problem(start, end, False, [friend]))
    beside = Obstacle((Circle(1000 + 2 * FOOT, 1700, FOOT),), enemy=False, mounted=False)
    assert movement_problem(start, end, False, [beside]) is None  # brushing past is fine
    enemy = Obstacle((Circle(1000 + 2 * FOOT, 1700, FOOT),), enemy=True, mounted=False)
    assert "contact with an enemy" in str(movement_problem(start, end, False, [enemy]))
    resting = Obstacle((Circle(1000, 2400 + 2 * FOOT, FOOT),), enemy=False, mounted=False)
    assert "end in contact" in str(movement_problem(start, end, False, [resting]))


@pytest.mark.parametrize(
    ("mounted", "gap", "blocked"),
    [
        (False, BANDS["S"], True),
        (False, BANDS["S"] + 1, False),
        (True, BANDS["M"], True),
        (True, BANDS["M"] + 1, False),
    ],
)
def test_gaps_within_s_or_m_of_another_unit_are_impassable(
    mounted: bool, gap: int, blocked: bool
) -> None:
    radius = HORSE if mounted else FOOT
    a, b = Circle(3000, 3000, radius), Circle(3000 + 2 * radius + gap, 3000, radius)
    middle = (a.x + b.x) // 2
    start, end = [Circle(middle, 2300, FOOT)], [Circle(middle, 3700, FOOT)]
    wall = Obstacle((a, b), enemy=False, mounted=mounted)
    problem = movement_problem(start, end, False, [wall])
    assert (problem is not None and "gap" in problem) is blocked


def test_cohesion_and_overlap_are_checked_after_the_move() -> None:
    starts = list(line(3000, 3000, 2))
    apart = [Circle(3000, 3000, FOOT), Circle(3000 + 2 * FOOT + BANDS["VS"] + 1, 3000, FOOT)]
    assert "connected" in str(movement_problem(starts, apart, False, []))
    stacked = [Circle(3000, 3000, FOOT), Circle(3100, 3000, FOOT)]
    assert "overlap" in str(movement_problem(starts, stacked, False, []))


def test_manoeuvre_needs_more_than_l_from_every_enemy() -> None:
    own = [Circle(3000, 3000, FOOT)]
    at_l = Obstacle((Circle(3000, 3000 + 2 * FOOT + BANDS["L"], FOOT),), enemy=True, mounted=False)
    assert manoeuvre_problem(own, [at_l]) is not None
    beyond = Obstacle(
        (Circle(3000, 3001 + 2 * FOOT + BANDS["L"], FOOT),), enemy=True, mounted=False
    )
    assert manoeuvre_problem(own, [beyond]) is None
    friend = Obstacle(at_l.figures, enemy=False, mounted=False)
    assert manoeuvre_problem(own, [friend]) is None
    # During the move the unit must stay at least L away: exactly L is fine, one quantum less is not.
    start, end = [Circle(3000, 3000, FOOT)], [Circle(3000 + BANDS["M"], 3000, FOOT)]
    for gap, ok in ((BANDS["L"], True), (BANDS["L"] - 1, False)):
        enemy = Obstacle(
            (Circle(3000 + BANDS["M"] // 2, 3000 + 2 * FOOT + gap, FOOT),),
            enemy=True,
            mounted=False,
        )
        problem = movement_problem(start, end, False, [enemy], manoeuvre=True)
        assert (problem is None) == ok, (gap, problem)


def test_web_battle_fixture_matches_the_server_contract() -> None:
    """The web reducer's battle fixture is the API's actual public contract."""
    engine, rng = battle_engine()
    start = engine.head
    initial_game = project(engine.state.rules)

    def ok(kind: str, payload: Any, seat: str = "seat-1") -> None:
        assert isinstance(play(engine, kind, payload, seat), Accepted), (kind, payload)

    finish_pregame(engine, rng)
    activation_turn(
        engine,
        rng,
        (1, 4, 6, 6),
        ["activate_hero_or_hearthguards", "activate_levies", "activation_pool"],
    )
    warlord = unit(engine, "seat-1", "warlord")
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    ok("ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": hero_die})
    ok("MOVE_UNIT", {"figures": moved(warlord["figures"], dy=BANDS["S"])})
    warriors = unit(engine, "seat-1", "warriors")
    ok("ACTIVATE_UNIT", {"unit_id": warriors["id"], "action": "manoeuvre", "die_id": None})
    ok("MOVE_UNIT", {"figures": moved(warriors["figures"], dy=BANDS["S"])})
    ok("END_TURN", {})
    rng.push(5, 6, 1, 2)  # dice 1 (taken back), 4, 5, and 6
    ok("ROLL_SAGA_DICE", {"reclaim_die_ids": ["seat-2/die/1"]}, "seat-2")
    ok("PLACE_SAGA_DIE", {"die_id": "seat-2/die/4", "ability_id": "activation_pool"}, "seat-2")
    rng.push(3, 3)
    ok("TRIGGER_ORDERS_ABILITY", {"die_id": "seat-2/die/4"}, "seat-2")
    ok(
        "PLACE_SAGA_DIE",
        {"die_id": "seat-2/die/1", "ability_id": "activate_hero_or_hearthguards"},
        "seat-2",
    )
    ok("END_ORDERS", {}, "seat-2")
    hearthguards = unit(engine, "seat-2", "hearthguards")
    ok(
        "ACTIVATE_UNIT",
        {"unit_id": hearthguards["id"], "action": "rest", "die_id": "seat-2/die/1"},
        "seat-2",
    )

    seats = [{"seat_id": s, "claimed": True, "connected": True} for s in ("seat-1", "seat-2")]

    def snapshot(game: Any, position: int, version: int) -> dict[str, Any]:
        return {
            "kind": "EVENT",
            "type": "TABLE_SNAPSHOT",
            "seq": position + 2,
            "payload": {
                "game": game,
                "position": position,
                "state_version": version,
                "status": "active",
                "seats": seats,
                "self_seat_id": "seat-1",
            },
        }

    fixture = {
        "initial": snapshot(initial_game, start.position, start.state_version),
        "events": [
            {
                "kind": "EVENT",
                "type": e.event.type,
                "seq": e.position + 2,
                "position": e.position,
                "state_version": e.state_version,
                "payload": dict(e.event.payload),
            }
            for e in engine.store_events(start.position)
        ],
        "final": snapshot(
            project(engine.state.rules), engine.head.position, engine.head.state_version
        ),
    }
    path = Path(__file__).resolve().parents[3] / "apps/web/tests/fixtures/battle.json"
    if os.environ.get("UPDATE_DEPLOYMENT_FIXTURE") == "1":
        path.write_text(json.dumps(fixture, indent=2) + "\n")
    assert json.loads(path.read_text()) == fixture


def answered(engine: Engine, response: str) -> list[str]:
    """Seat-2 answers the open fatigue window; the event types it produced."""
    before = engine.head.position
    assert isinstance(
        play(engine, "RESPOND_TO_ACTIVATION", {"response": response}, "seat-2"), Accepted
    )
    return [e.event.type for e in engine.store_events(before)]


def test_two_fatigue_cancel_an_activation_that_then_does_not_count() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    refused(
        engine, "RESPOND_TO_ACTIVATION", {"response": "accept"}, "no_response_pending", "seat-2"
    )
    for _ in range(3):
        warlord = unit(engine, "seat-1", "warlord")
        hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
        play(
            engine,
            "ACTIVATE_UNIT",
            {"unit_id": warlord["id"], "action": "move", "die_id": hero_die},
        )
        answer(engine)
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)})
    warlord = unit(engine, "seat-1", "warlord")
    assert (warlord["fatigue"], warlord["activations_this_turn"]) == (2, 3)
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": hero_die})
    assert engine.state.rules.pending_response == {
        "unit_id": warlord["id"],
        "action": "move",
        "target_unit_id": None,
        "can_cancel": True,
        "can_reduce": True,
    }
    assert project(engine.state.rules)["turn"]["pending_response"] is not None
    # The active seat waits; only the opponent can answer.
    refused(
        engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)}, "awaiting_response"
    )
    refused(engine, "END_TURN", {}, "awaiting_response")
    refused(engine, "RESPOND_TO_ACTIVATION", {"response": "accept"}, "opponent_only")
    assert answered(engine, "cancel") == ["FATIGUE_CHANGED", "ACTIVATION_CANCELLED"]
    after = unit(engine, "seat-1", "warlord")
    # Two fatigue removed; the die is lost and the cancelled move is not counted (p.31).
    assert (after["fatigue"], after["activations_this_turn"]) == (0, 3)
    assert after["figures"] == warlord["figures"]
    assert die(engine, "seat-1", 4)["state"] == "available"
    assert engine.state.rules.pending_activation is None
    assert engine.state.rules.pending_response is None
    assert isinstance(play(engine, "END_TURN"), Accepted)


def test_a_cancelled_rest_still_allows_a_rest_as_first_activation() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    for _ in range(4):
        warlord = unit(engine, "seat-1", "warlord")
        hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
        play(
            engine,
            "ACTIVATE_UNIT",
            {"unit_id": warlord["id"], "action": "move", "die_id": hero_die},
        )
        answer(engine)
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)})
    play(engine, "END_TURN")
    activation_turn(engine, rng, (2, 2, 2, 2), [])
    play(engine, "END_TURN", {}, "seat-2")
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    warlord = unit(engine, "seat-1", "warlord")
    assert warlord["fatigue"] == 3
    rest = {
        "unit_id": warlord["id"],
        "action": "rest",
        "die_id": placed_on(engine, "seat-1", "activate_hero_or_hearthguards"),
    }
    play(engine, "ACTIVATE_UNIT", rest)
    pending = engine.state.rules.pending_response
    assert pending is not None and (pending["can_cancel"], pending["can_reduce"]) == (True, False)
    refused(engine, "RESPOND_TO_ACTIVATION", {"response": "reduce"}, "cannot_reduce", "seat-2")
    assert answered(engine, "cancel") == ["FATIGUE_CHANGED", "ACTIVATION_CANCELLED"]
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 1
    # The cancelled rest was not an activation, so the Warlord may still rest; one fatigue
    # cannot cancel anything, so no window opens.
    rest["die_id"] = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    assert isinstance(play(engine, "ACTIVATE_UNIT", rest), Accepted)
    assert engine.state.rules.pending_response is None
    after = unit(engine, "seat-1", "warlord")
    assert (after["fatigue"], after["activations_this_turn"]) == (0, 1)


def test_one_fatigue_limits_a_move_to_s() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    for _ in range(2):
        warlord = unit(engine, "seat-1", "warlord")
        hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
        play(
            engine,
            "ACTIVATE_UNIT",
            {"unit_id": warlord["id"], "action": "move", "die_id": hero_die},
        )
        assert engine.state.rules.pending_response is None  # no fatigue yet at activation
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)})
    warlord = unit(engine, "seat-1", "warlord")
    assert warlord["fatigue"] == 1
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": hero_die})
    pending = engine.state.rules.pending_response
    assert pending is not None and (pending["can_cancel"], pending["can_reduce"]) == (False, True)
    refused(engine, "RESPOND_TO_ACTIVATION", {"response": "cancel"}, "not_enough_fatigue", "seat-2")
    assert answered(engine, "reduce") == ["FATIGUE_CHANGED", "ACTIVATION_REDUCED"]
    assert engine.state.rules.pending_reduced
    assert project(engine.state.rules)["turn"]["pending_activation"]["reduced"] is True
    assert unit(engine, "seat-1", "warlord")["fatigue"] == 0
    refused(
        engine,
        "MOVE_UNIT",
        {"figures": moved(warlord["figures"], dy=BANDS["S"] + 1)},
        "invalid_move",
    )
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=BANDS["S"])}), Accepted
    )
    # The third move still inflicts its repeat fatigue; the limit ends with the move.
    after = unit(engine, "seat-1", "warlord")
    assert (after["fatigue"], after["activations_this_turn"]) == (1, 3)
    assert not engine.state.rules.pending_reduced
    hero_die = placed_on(engine, "seat-1", "activate_hero_or_hearthguards")
    play(engine, "ACTIVATE_UNIT", {"unit_id": after["id"], "action": "move", "die_id": hero_die})
    assert answered(engine, "accept") == ["ACTIVATION_ACCEPTED"]
    assert not engine.state.rules.pending_reduced
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": moved(after["figures"], dy=BANDS["M"])}), Accepted
    )


def test_an_l_move_bends_once_after_a_full_m() -> None:
    m = BANDS["M"]
    horse = [Circle(3000, 3000, HORSE)]
    via = [Circle(3000 + m, 3000, HORSE)]
    end = [Circle(3000 + m, 3000 + m, HORSE)]
    assert movement_problem(horse, end, True, [], vias=via) is None
    # A friendly figure on the straight diagonal blocks it, but not the bent path around it.
    block = Obstacle((Circle(3000 + m // 2, 3000 + m // 2, FOOT),), enemy=False, mounted=False)
    assert "cross" in str(movement_problem(horse, end, True, [block]))
    assert movement_problem(horse, end, True, [block], vias=via) is None
    # Each leg is checked: the same figure on the second leg blocks the bent path.
    late = Obstacle((Circle(3000 + m, 3000 + m // 2, FOOT),), enemy=False, mounted=False)
    assert "cross" in str(movement_problem(horse, end, True, [late], vias=via))
    # The first stick is used in full (one quantum of rounding allowed); the second at most M.
    nearly = [Circle(3000 + m - 1, 3000, HORSE)]
    assert (
        movement_problem(horse, [Circle(3000 + m - 1, 3000 + m, HORSE)], True, [], vias=nearly)
        is None
    )
    short = [Circle(3000 + m - 2, 3000, HORSE)]
    assert "full M" in str(movement_problem(horse, end, True, [], vias=short))
    beyond = [Circle(3000 + m, 3001 + m, HORSE)]
    assert "after turning" in str(movement_problem(horse, beyond, True, [], vias=via))
    # Only L movers bend, and never when the move is limited to S.
    foot = [Circle(3000, 3000, FOOT)]
    foot_end, foot_via = [Circle(3000 + m, 3000 + m, FOOT)], [Circle(3000 + m, 3000, FOOT)]
    assert "moves L" in str(movement_problem(foot, foot_end, False, [], vias=foot_via))
    assert "limited to S" in str(movement_problem(horse, end, True, [], reduced=True, vias=via))
    marsh: Any = {
        "id": "terrain/1",
        "type_id": "marsh",
        "size": "small",
        "x_q": 3000 + m,
        "y_q": 3000 + m // 2,
        "radius_q": 400,
    }
    assert "straight line" in str(
        movement_problem(horse, end, True, [], terrain=(marsh,), vias=via)
    )


def test_a_mounted_unit_splits_its_move_through_the_engine() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    activation_turn(engine, rng, (1, 1, 1, 1), [])
    play(engine, "END_TURN")
    activation_turn(engine, rng, (1, 1, 1, 1), ["activate_hero_or_hearthguards"] * 4)
    rider = unit(engine, "seat-2", "warlord")
    f, m = rider["figures"][0], BANDS["M"]
    via = {"id": f["id"], "x_q": f["x_q"] + m, "y_q": f["y_q"]}
    end = {"id": f["id"], "x_q": f["x_q"] + m, "y_q": f["y_q"] - m}
    hero_die = placed_on(engine, "seat-2", "activate_hero_or_hearthguards")
    activate = {"unit_id": rider["id"], "action": "move", "die_id": hero_die}
    assert isinstance(play(engine, "ACTIVATE_UNIT", activate, "seat-2"), Accepted)
    refused(engine, "MOVE_UNIT", {"figures": [end], "vias": [via, via]}, "invalid_move", "seat-2")
    stranger = {**via, "id": "seat-2/unit/9/figure/1"}
    refused(engine, "MOVE_UNIT", {"figures": [end], "vias": [stranger]}, "invalid_move", "seat-2")
    assert isinstance(
        play(engine, "MOVE_UNIT", {"figures": [end], "vias": [via]}, "seat-2"), Accepted
    )
    moved_event = next(
        e.event for e in reversed(engine.store_events()) if e.event.type == "UNIT_MOVED"
    )
    assert moved_event.payload["vias"] == [via]
    schema = PROTOCOL_SCHEMA["events"]["UNIT_MOVED"]["payload"]
    assert schema_error(dict(moved_event.payload), schema, "UNIT_MOVED") is None
    after = unit(engine, "seat-2", "warlord")["figures"][0]
    assert (after["x_q"], after["y_q"]) == (end["x_q"], end["y_q"])


def test_a_placement_draft_is_confirmed_all_or_nothing() -> None:
    engine, rng = battle_engine()
    finish_pregame(engine, rng)
    rng.push(1, 4, 6, 6)  # normal, uncommon, rare, rare
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []})
    hero, warriors, pool = "activate_hero_or_hearthguards", "activate_warriors", "activation_pool"
    draft = [
        {"die_id": "seat-1/die/1", "ability_id": hero},
        {"die_id": "seat-1/die/3", "ability_id": pool},
        {"die_id": "seat-1/die/4", "ability_id": warriors},
    ]
    # One die that cannot pay, a die placed twice, or a die not rolled: nothing is placed.
    wrong = [*draft[:2], {"die_id": "seat-1/die/2", "ability_id": pool}]
    refused(engine, "PLACE_SAGA_DICE", {"placements": wrong}, "wrong_face")
    refused(engine, "PLACE_SAGA_DICE", {"placements": [draft[0], draft[0]]}, "invalid_die")
    stray = [{"die_id": "seat-1/die/7", "ability_id": hero}]
    refused(engine, "PLACE_SAGA_DICE", {"placements": stray}, "invalid_die")
    refused(
        engine,
        "PLACE_SAGA_DICE",
        {"placements": [{"die_id": "x", "ability_id": hero}]},
        "invalid_die",
    )
    refused(engine, "PLACE_SAGA_DICE", {"placements": draft}, "not_your_turn", "seat-2")
    before = engine.head.position
    assert isinstance(play(engine, "PLACE_SAGA_DICE", {"placements": draft}), Accepted)
    events = [e.event for e in engine.store_events(before)]
    assert [(e.type, e.payload["die_id"], e.payload["ability_id"]) for e in events] == [
        ("SAGA_DIE_PLACED", p["die_id"], p["ability_id"]) for p in draft
    ]
    assert [die(engine, "seat-1", n)["state"] for n in (1, 2, 3, 4)] == [
        "placed",
        "inactive",
        "placed",
        "placed",
    ]
    # Placed dice stay placed: the next draft only takes dice still rolled.
    refused(engine, "PLACE_SAGA_DICE", {"placements": draft[:1]}, "invalid_die")
    play(engine, "END_ORDERS")
    refused(engine, "PLACE_SAGA_DICE", {"placements": draft[:1]}, "wrong_step")
