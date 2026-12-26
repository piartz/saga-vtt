"""MVP M5a: shooting with range, sight, cover, Combat Bonus, fatigue, and casualties (R16, R17, R20)."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

from test_deployment import play, refused
from test_turns import DiceRng

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, Command, InMemoryEventStore, Plan, Rejection
from app.geometry import INCH
from app.rules.saga import GameConfig, SagaRules, project, saga_engine
from app.rules.saga.deployment import BANDS
from app.rules.saga.scoring import score
from app.rules.saga.shooting import can_see, cover, shooters, suggest_casualties
from test_deployment import PACK, place_terrain

BUNDLES = [{"profile_id": "levies", "points": 2}, {"profile_id": "warriors", "points": 2}]
FRONT_1 = 3048 - 125  # seat-1 front rank: bases touch the zone's far edge
FRONT_2 = 6096 + 125  # seat-2 front rank: exactly L from seat-1's front rank, edge to edge


def grid(x: int, y: int, columns: int, count: int, dy: int) -> list[dict[str, int]]:
    return [{"x_q": x + (i % columns) * 270, "y_q": y + (i // columns) * dy} for i in range(count)]


def deploy(engine: Any, seat: str, loadout: str, figures: list[dict[str, int]]) -> None:
    result = play(engine, "DEPLOY_UNIT", {"loadout_id": loadout, "figures": figures}, seat)
    assert isinstance(result, Accepted), result


def shooting_engine(store: InMemoryEventStore | None = None) -> tuple[Any, DiceRng]:
    """Seat-1 Bow Levies face seat-2 Warriors exactly L apart; seat-2's Warlord stands
    opposite the bows' last column, within S of those Warriors."""
    rng = DiceRng(6, 2)
    engine = saga_engine("shooting", GameConfig(points=4), rng=rng, store=store)
    for seat in ("seat-1", "seat-2"):
        engine.execute(Command("CLAIM_SEAT", "connection", {"seat_id": seat}))
    for seat in ("seat-1", "seat-2"):
        play(engine, "SUBMIT_RECRUITMENT", {"bundles": BUNDLES, "exchange": None}, seat)
    play(engine, "ROLL_FIRST_PLAYER")
    place_terrain(engine)
    play(engine, "DECLARE_UNIT_COUNT", {"units": 5})
    deploy(engine, "seat-1", "warlord-foot", [{"x_q": 800, "y_q": 1500}])
    deploy(engine, "seat-1", "levies-bow", grid(4000, FRONT_1, 6, 12, -270))
    deploy(engine, "seat-1", "warriors-foot", grid(8000, 1500, 4, 8, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    deploy(engine, "seat-2", "warriors-foot", grid(4000, FRONT_2, 4, 8, 270))
    deploy(engine, "seat-2", "warlord-foot", [{"x_q": 5350, "y_q": FRONT_2}])
    deploy(engine, "seat-2", "warriors-foot", grid(800, 6700, 4, 8, 270))
    deploy(engine, "seat-2", "levies-foot", grid(7000, 6700, 4, 12, 270))
    deploy(engine, "seat-2", "levies-foot", grid(9000, 6700, 4, 12, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, "seat-2"), Accepted)
    deploy(engine, "seat-1", "levies-foot", grid(9500, 1500, 4, 12, 270))
    deploy(engine, "seat-1", "warriors-foot", grid(6300, 1500, 4, 8, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    # Pregame: seat-2 keeps a rare die on Combat Bonus for defence.
    rng.push(1, 4, 6)
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, "seat-2")
    for number, ability in ((1, "activate_warriors"), (2, "activate_levies"), (3, "combat_bonus")):
        play(
            engine,
            "PLACE_SAGA_DIE",
            {"die_id": f"seat-2/die/{number}", "ability_id": ability},
            "seat-2",
        )
    play(engine, "END_ORDERS", {}, "seat-2")
    return engine, rng


def unit(engine: Any, seat: str, loadout: str) -> dict[str, Any]:
    return next(
        u for u in engine.state.rules.units if u["seat_id"] == seat and u["loadout_id"] == loadout
    )


def combat(engine: Any) -> dict[str, Any]:
    assert engine.state.rules.combat is not None
    return engine.state.rules.combat


def test_a_full_turn_of_shooting_with_bonuses_fatigue_choice_and_destruction() -> None:
    store = InMemoryEventStore()
    engine, rng = shooting_engine(store)
    start, initial_game = engine.head, project(engine.state.rules)
    rng.push(4, 5, 6, 6, 1)  # five generated dice
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []})
    for number, ability in (
        (1, "activate_levies"),
        (2, "activate_levies"),
        (3, "activate_levies"),
        (4, "combat_bonus"),
        (5, "combat_bonus"),
    ):
        assert isinstance(
            play(
                engine, "PLACE_SAGA_DIE", {"die_id": f"seat-1/die/{number}", "ability_id": ability}
            ),
            Accepted,
        )
    play(engine, "END_ORDERS")
    bows = unit(engine, "seat-1", "levies-bow")
    warriors = next(
        u
        for u in engine.state.rules.units
        if u["seat_id"] == "seat-2"
        and any(f["y_q"] == FRONT_2 for f in u["figures"])
        and u["profile_id"] == "warriors"
    )
    refused(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": unit(engine, "seat-1", "levies-foot")["id"],
            "action": "shoot",
            "die_id": "seat-1/die/1",
            "target_unit_id": warriors["id"],
        },
        "cannot_shoot",
    )

    # Shot 1: only the four front-rank bows facing the Warriors are within L: ceil(4 x 1/2) = 2 dice.
    shoot = {
        "unit_id": bows["id"],
        "action": "shoot",
        "die_id": "seat-1/die/1",
        "target_unit_id": warriors["id"],
    }
    assert isinstance(play(engine, "ACTIVATE_UNIT", shoot), Accepted)
    c = combat(engine)
    assert (len(c["shooter_ids"]), c["starting_pool"], c["armour"], c["cover"], c["save_on"]) == (
        4,
        2,
        4,
        "none",
        4,
    )
    refused(engine, "END_TURN", {}, "combat_pending")
    refused(engine, "CLOSE_RANKS", {"close": True}, "wrong_step", "seat-2")  # never against shooting
    refused(engine, "PASS_COMBAT", {}, "not_your_opportunity", "seat-2")
    # A rare die on Combat Bonus grants two dice, but attacks never exceed twice the starting pool.
    assert isinstance(play(engine, "TRIGGER_COMBAT_ABILITY", {"die_id": "seat-1/die/4"}), Accepted)
    assert combat(engine)["attack_dice"] == 4
    refused(engine, "USE_ENEMY_FATIGUE", {}, "no_fatigue", "seat-2")
    assert isinstance(
        play(engine, "TRIGGER_COMBAT_ABILITY", {"die_id": "seat-2/die/3"}, "seat-2"), Accepted
    )
    assert combat(engine)["defence_bonus"] == 2
    # Another Combat Bonus would make five attack dice; the excess over twice the pool is lost.
    assert isinstance(play(engine, "TRIGGER_COMBAT_ABILITY", {"die_id": "seat-1/die/5"}), Accepted)
    assert combat(engine)["attack_dice"] == 4
    play(engine, "PASS_COMBAT", {}, "seat-2")
    rng.push(6, 5, 4, 1)  # three hits against Armour 4
    rng.push(4, 4, 2, 1, 1)  # 3 hits + 2 bonus defence dice: two saves
    assert isinstance(play(engine, "PASS_COMBAT"), Accepted)
    c = combat(engine)
    assert (c["hits"], c["cancelled"], c["casualties"], c["step"]) == (3, 2, 1, "casualties")
    suggested = c["suggested_casualty_ids"]
    target = {f["id"]: f for f in unit_by_id(engine, warriors["id"])["figures"]}
    assert target[suggested[0]]["y_q"] == FRONT_2 + 270  # the back rank, furthest from the bows
    refused(engine, "REMOVE_CASUALTIES", {"figure_ids": suggested}, "defender_only")
    refused(
        engine,
        "REMOVE_CASUALTIES",
        {"figure_ids": [*suggested, next(iter(target))]},
        "invalid_casualties",
        "seat-2",
    )
    front = next(fid for fid, f in target.items() if f["y_q"] == FRONT_2)
    assert isinstance(
        play(engine, "REMOVE_CASUALTIES", {"figure_ids": [front]}, "seat-2"), Accepted
    )
    assert len(unit_by_id(engine, warriors["id"])["figures"]) == 7
    result = engine.state.rules.last_combat
    assert result["casualty_ids"] == [front] and result["hits"] == 3 and not result["destroyed"]
    bows = unit_by_id(engine, bows["id"])
    assert (
        bows["fatigue"],
        bows["activations_this_turn"],
        bows["move_charge_shoot_this_turn"],
    ) == (0, 1, 1)

    # Shot 2 at the Warlord: one bow in range, one die; destruction tires the Warriors within S,
    # and a second shot this turn tires the bows.
    warlord = unit(engine, "seat-2", "warlord-foot")
    play(
        engine,
        "ACTIVATE_UNIT",
        {**shoot, "die_id": "seat-1/die/2", "target_unit_id": warlord["id"]},
    )
    assert (len(combat(engine)["shooter_ids"]), combat(engine)["armour"]) == (1, 5)
    play(engine, "PASS_COMBAT")
    rng.push(6, 2)
    play(engine, "PASS_COMBAT", {}, "seat-2")
    # Resilience(1) could save the Warlord for a fatigue (P11.2); the defender declines.
    assert combat(engine)["step"] == "casualties"
    assert combat(engine)["prevention"] == {
        "resilience_x": 1,
        "resilience_max": 1,
        "bodyguard_ids": [],
    }
    saved = SagaRules(PACK).decide(
        engine.state.rules,
        Command("REMOVE_CASUALTIES", "seat-2", {"figure_ids": [], "resilience": 1}),
    )
    assert isinstance(saved, Plan)
    assert [e.type for e in saved.events][:2] == ["FATIGUE_CHANGED", "COMBAT_ENDED"]
    assert saved.events[1].payload["result"]["resilience_cancelled"] == 1
    too_many = {"figure_ids": [], "resilience": 2}
    refused(engine, "REMOVE_CASUALTIES", too_many, "invalid_prevention", "seat-2")
    fallen = {"figure_ids": [f["id"] for f in warlord["figures"]], "resilience": 0}
    assert isinstance(play(engine, "REMOVE_CASUALTIES", fallen, "seat-2"), Accepted)
    assert all(u["id"] != warlord["id"] for u in engine.state.rules.units)
    assert engine.state.rules.last_combat["destroyed"]
    assert unit_by_id(engine, warriors["id"])["fatigue"] == 1
    assert unit_by_id(engine, bows["id"])["fatigue"] == 1
    reasons = [
        e.event.payload["reason"]
        for e in engine.store_events()
        if e.event.type == "FATIGUE_CHANGED"
    ]
    assert reasons[-2:] == ["unit_destroyed", "repeated_activation"]

    # Shot 3: the defender spends the bows' fatigue for +1 Armour.
    play(engine, "ACTIVATE_UNIT", {**shoot, "die_id": "seat-1/die/3"})
    play(engine, "PASS_COMBAT")
    assert isinstance(play(engine, "USE_ENEMY_FATIGUE", {}, "seat-2"), Accepted)
    assert combat(engine)["armour"] == 5 and unit_by_id(engine, bows["id"])["fatigue"] == 0
    play(engine, "PASS_COMBAT")
    rng.push(5, 4)  # one hit against Armour 5
    rng.push(6)  # saved
    play(engine, "PASS_COMBAT", {}, "seat-2")
    assert engine.state.rules.combat is None
    assert engine.state.rules.last_combat["casualty_ids"] == []
    assert unit_by_id(engine, bows["id"])["fatigue"] == 1
    # The loss ledger feeds massacre points: one Warrior and the whole Warlord unit.
    losses = {(e["seat_id"], e["profile_id"]): (e["figures"], e["units_destroyed"]) for e in engine.state.rules.ledger}
    assert losses == {("seat-2", "warlord"): (1, 1), ("seat-2", "warriors"): (1, 0)}
    assert score(PACK, engine.state.rules.ledger, "seat-1")["points"] == 4 + 1 + 1
    # Every event and the projection match the schema, and replay rebuilds the same game.
    assert (
        schema_error(
            project(engine.state.rules), PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game"
        )
        is None
    )
    for stored in engine.store_events():
        assert (
            schema_error(
                dict(stored.event.payload),
                PROTOCOL_SCHEMA["events"][stored.event.type]["payload"],
                stored.event.type,
            )
            is None
        )
    rebuilt = saga_engine("shooting", GameConfig(points=4), store=store, rng=DiceRng())
    assert project(rebuilt.state.rules) == project(engine.state.rules)
    check_web_fixture(engine, start, initial_game, "shooting.json")


def check_web_fixture(engine: Any, start: Any, initial_game: Any, name: str) -> None:
    """The web reducer's combat fixtures are the API's actual public contract."""
    seats = [{"seat_id": s, "claimed": True, "connected": True} for s in ("seat-1", "seat-2")]

    def snapshot(game: Any, position: int, version: int) -> dict[str, Any]:
        return {"kind": "EVENT", "type": "TABLE_SNAPSHOT", "seq": position + 2, "payload": {
            "game": game, "position": position, "state_version": version, "status": "active",
            "seats": seats, "self_seat_id": "seat-2"}}

    fixture = {
        "initial": snapshot(initial_game, start.position, start.state_version),
        "events": [
            {"kind": "EVENT", "type": e.event.type, "seq": e.position + 2, "position": e.position,
             "state_version": e.state_version, "payload": dict(e.event.payload)}
            for e in engine.store_events(start.position)
        ],
        "final": snapshot(project(engine.state.rules), engine.head.position, engine.head.state_version),
    }
    path = Path(__file__).resolve().parents[3] / "apps/web/tests/fixtures" / name
    if os.environ.get("UPDATE_DEPLOYMENT_FIXTURE") == "1":
        path.write_text(json.dumps(fixture, indent=2) + "\n")
    assert json.loads(path.read_text()) == fixture


def unit_by_id(engine: Any, unit_id: str) -> dict[str, Any]:
    return next(u for u in engine.state.rules.units if u["id"] == unit_id)


def figure(fid: str, x: int, y: int, r: int = 125) -> dict[str, Any]:
    return {"id": fid, "x_q": x, "y_q": y, "radius_q": r}


def make_unit(uid: str, seat: str, loadout: str, figures: list[dict[str, Any]]) -> Any:
    profile = loadout.split("-")[0]
    return {
        "id": uid,
        "seat_id": seat,
        "profile_id": profile,
        "loadout_id": loadout,
        "original_count": len(figures),
        "fatigue": 0,
        "activations_this_turn": 0,
        "move_charge_shoot_this_turn": 0,
        "figures": figures,
    }


def test_sight_is_blocked_by_bases_third_party_gaps_and_high_terrain() -> None:
    bows = make_unit("a", "seat-1", "levies-bow", [figure("a1", 3000, 2000)])
    target = make_unit(
        "t", "seat-2", "warriors-foot", [figure("t1", 3000, 4000), figure("t2", 3000, 4400)]
    )
    blocker = make_unit(
        "b", "seat-2", "warriors-foot", [figure("b1", 2400, 3000), figure("b2", 3600, 3000)]
    )
    units = (bows, target)
    shooter, front, back = bows["figures"][0], target["figures"][0], target["figures"][1]
    assert can_see(shooter, front, bows, target, units, ())
    assert not can_see(shooter, back, bows, target, units, ())  # the front figure is in the way
    # Two figures of a third unit 4.7 inches apart: the space between them still blocks sight.
    assert not can_see(shooter, front, bows, target, (*units, blocker), ())
    wide = make_unit(
        "b", "seat-2", "warriors-foot", [figure("b1", 1000, 3000), figure("b2", 1600, 3000)]
    )
    assert can_see(shooter, front, bows, target, (*units, wide), ())
    woods = {
        "id": "w",
        "type_id": "woods",
        "size": "small",
        "x_q": 3000,
        "y_q": 3000,
        "radius_q": 508,
    }
    fields = {**woods, "type_id": "fields"}
    assert not can_see(shooter, front, bows, target, units, (woods,))  # through high terrain
    assert can_see(shooter, front, bows, target, units, (fields,))  # low terrain does not block
    in_woods = {**woods, "y_q": 2000}
    assert can_see(shooter, front, bows, target, units, (in_woods,))  # seeing out of the woods


def test_cover_needs_every_whole_base_inside_covering_terrain() -> None:
    target = make_unit(
        "t", "seat-2", "warriors-foot", [figure("t1", 3000, 4000), figure("t2", 3270, 4000)]
    )
    woods = {
        "id": "w",
        "type_id": "woods",
        "size": "small",
        "x_q": 3135,
        "y_q": 4000,
        "radius_q": 762,
    }
    rocky = {**woods, "type_id": "rocky_ground"}
    assert cover(PACK, target, (woods,)) == "light"
    assert cover(PACK, target, (rocky,)) == "solid"
    assert cover(PACK, target, ({**woods, "x_q": 3135 + 700},)) == "none"  # one base sticks out
    riders = make_unit("h", "seat-2", "hearthguards-horse", [figure("h1", 3135, 4000, 200)])
    assert cover(PACK, riders, (woods,)) == "none"  # horses never benefit from cover


def test_range_is_l_edge_to_edge_and_casualty_suggestions_keep_the_chain() -> None:
    engine, _ = shooting_engine()
    state = engine.state.rules
    bows = unit(engine, "seat-1", "levies-bow")
    warriors = next(
        u
        for u in state.units
        if u["seat_id"] == "seat-2"
        and u["profile_id"] == "warriors"
        and u["figures"][0]["y_q"] == FRONT_2
    )
    assert len(shooters(PACK, state, bows, warriors)) == 4
    nudged = [{**f, "y_q": f["y_q"] + 1} for f in warriors["figures"]]
    moved_state = replace(
        state,
        units=tuple(
            {**u, "figures": nudged} if u["id"] == warriors["id"] else u for u in state.units
        ),
    )
    assert shooters(PACK, moved_state, bows, {**warriors, "figures": nudged}) == []
    # A three-figure line: the middle figure can never be a casualty on its own.
    line = make_unit(
        "l",
        "seat-2",
        "warriors-foot",
        [figure("l1", 1000, 6500), figure("l2", 1300, 6500), figure("l3", 1600, 6500)],
    )
    probe = replace(state, units=(*state.units, line), combat={"attacker_unit_id": bows["id"]})  # type: ignore[arg-type]
    assert suggest_casualties(probe, line, 1) != ["l2"]
    assert INCH * 12 == BANDS["L"]


def test_a_fatigued_shooter_can_only_be_cancelled_by_the_opponent() -> None:
    engine, rng = shooting_engine()
    rng.push(4, 5, 6, 6, 1)
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []})
    for number in (1, 2, 3):
        payload = {"die_id": f"seat-1/die/{number}", "ability_id": "activate_levies"}
        play(engine, "PLACE_SAGA_DIE", payload)
    play(engine, "END_ORDERS")
    bows = unit(engine, "seat-1", "levies-bow")
    warriors = next(
        u
        for u in engine.state.rules.units
        if u["seat_id"] == "seat-2" and any(f["y_q"] == FRONT_2 for f in u["figures"])
    )
    rules = SagaRules(PACK)

    def tired(fatigue: int) -> Any:
        units = tuple(
            {**u, "fatigue": fatigue} if u["id"] == bows["id"] else u
            for u in engine.state.rules.units
        )
        return replace(engine.state.rules, units=units)

    def kinds(decision: Any) -> list[str]:
        assert isinstance(decision, Plan), decision
        return [e.type for e in decision.events]

    shoot = Command(
        "ACTIVATE_UNIT",
        "seat-1",
        {
            "unit_id": bows["id"],
            "action": "shoot",
            "die_id": "seat-1/die/1",
            "target_unit_id": warriors["id"],
        },
    )
    # One fatigue cannot limit a shot, so the shooting starts at once.
    assert kinds(rules.decide(tired(1), shoot)) == ["UNIT_ACTIVATED", "SHOOTING_STARTED"]
    state = tired(2)
    plan = rules.decide(state, shoot)
    assert kinds(plan) == ["UNIT_ACTIVATED", "ACTIVATION_RESPONSE_OFFERED"]
    for event in plan.events:
        state = rules.reduce(state, event)
    assert state.combat is None
    assert state.pending_response["target_unit_id"] == warriors["id"]
    reduce = Command("RESPOND_TO_ACTIVATION", "seat-2", {"response": "reduce"})
    rejected = rules.decide(state, reduce)
    assert isinstance(rejected, Rejection) and rejected.code == "cannot_reduce"
    accept = Command("RESPOND_TO_ACTIVATION", "seat-2", {"response": "accept"})
    plan = rules.decide(state, accept)
    assert kinds(plan) == ["ACTIVATION_ACCEPTED", "SHOOTING_STARTED"]
    for event in plan.events:
        state = rules.reduce(state, event)
    assert state.pending_response is None and state.combat is not None
    assert state.combat["attacker_unit_id"] == bows["id"]
