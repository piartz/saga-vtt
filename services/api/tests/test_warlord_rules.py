"""P11.1-P11.2: the Warlord's Determination, We Obey, Pride, Resilience, and Bodyguards
(CORE-2022 pp.36, 44; owner ruling Q02)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from test_deployment import PACK, answer, place_terrain, play, refused
from test_shooting import check_web_fixture, deploy, grid
from test_turns import DiceRng, activation_turn, moved

from app.commands.validation import PROTOCOL_SCHEMA, schema_error
from app.engine import Accepted, Command, Plan, Rejection
from app.rules.saga import GameConfig, SagaRules, project, saga_engine
from app.rules.saga.deployment import BANDS
from app.rules.saga.prevention import own_losses, resilience_max

BUNDLES = [{"profile_id": "hearthguards", "points": 2}, {"profile_id": "warriors", "points": 2}]
FRONT_1, FRONT_2 = 3048 - 125, 6096 + 125
HERO, WARRIORS = "activate_hero_or_hearthguards", "activate_warriors"


def warlord_engine(beside: str = "warriors-foot") -> tuple[Any, DiceRng]:
    """Seat-1's Warlord stands with Warriors within S of it, 12 inches from seat-2's Warlord
    and Warriors; seat-1's Hearthguards are far away. Seat-1 has rolled four dice."""
    rng = DiceRng(6, 2)
    engine = saga_engine("warlord", GameConfig(points=4), rng=rng)
    for seat in ("seat-1", "seat-2"):
        engine.execute(Command("CLAIM_SEAT", "connection", {"seat_id": seat}))
    for seat in ("seat-1", "seat-2"):
        play(engine, "SUBMIT_RECRUITMENT", {"bundles": BUNDLES, "exchange": None}, seat)
    play(engine, "ROLL_FIRST_PLAYER")
    place_terrain(engine)
    play(engine, "DECLARE_UNIT_COUNT", {"units": 4})
    deploy(engine, "seat-1", "warlord-foot", [{"x_q": 4000, "y_q": FRONT_1}])
    deploy(engine, "seat-1", "warriors-foot", grid(4400, FRONT_1, 4, 8, -270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    deploy(engine, "seat-2", "warlord-foot", [{"x_q": 4000, "y_q": FRONT_2}])
    other = "hearthguards-foot" if beside == "warriors-foot" else "warriors-foot"
    deploy(engine, "seat-2", beside, grid(4400, FRONT_2, 4, 8, 270))
    deploy(engine, "seat-2", other, grid(8000, 6700, 4, 8, 270))
    deploy(engine, "seat-2", "warriors-foot", grid(1000, 7000, 4, 8, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT", {}, "seat-2"), Accepted)
    deploy(engine, "seat-1", "hearthguards-foot", grid(8000, 1500, 4, 8, 270))
    deploy(engine, "seat-1", "warriors-foot", grid(1000, 1500, 4, 8, 270))
    assert isinstance(play(engine, "FINISH_DEPLOYMENT"), Accepted)
    rng.push(1, 4, 6)
    play(engine, "ROLL_SAGA_DICE", {"reclaim_die_ids": []}, "seat-2")
    for number, ability in ((1, WARRIORS), (2, "activate_levies"), (3, "combat_bonus")):
        payload = {"die_id": f"seat-2/die/{number}", "ability_id": ability}
        play(engine, "PLACE_SAGA_DIE", payload, "seat-2")
    play(engine, "END_ORDERS", {}, "seat-2")
    activation_turn(engine, rng, (1, 1, 1, 1), [HERO, HERO, HERO, WARRIORS])
    return engine, rng


def unit(engine: Any, seat: str, profile: str, x: int) -> dict[str, Any]:
    return next(
        u
        for u in engine.state.rules.units
        if u["seat_id"] == seat
        and u["profile_id"] == profile
        and min(f["x_q"] for f in u["figures"]) == x
    )


def grant(rule: str, source: dict[str, Any]) -> dict[str, str]:
    return {"rule_id": rule, "source_unit_id": source["id"]}


def free(engine: Any, target: dict[str, Any], rule: str, source: dict[str, Any]) -> Any:
    payload = {
        "unit_id": target["id"],
        "action": "move",
        "die_id": None,
        "grant": grant(rule, source),
    }
    return play(engine, "ACTIVATE_UNIT", payload)


def placed(engine: Any) -> int:
    return sum(d["state"] == "placed" for d in engine.state.rules.dice if d["seat_id"] == "seat-1")


def test_determination_is_one_free_activation_of_the_warlord_per_turn() -> None:
    engine, rng = warlord_engine()
    start, initial_game = engine.head, project(engine.state.rules)
    warlord = unit(engine, "seat-1", "warlord", 4000)
    warriors = unit(engine, "seat-1", "warriors", 4400)
    die_id = "seat-1/die/1"
    with_die = {
        "unit_id": warlord["id"],
        "action": "move",
        "die_id": die_id,
        "grant": grant("determination", warlord),
    }
    refused(engine, "ACTIVATE_UNIT", with_die, "invalid_grant")
    manoeuvre = {**with_die, "action": "manoeuvre", "die_id": None}
    refused(engine, "ACTIVATE_UNIT", manoeuvre, "invalid_die")
    refused(
        engine,
        "ACTIVATE_UNIT",
        {
            "unit_id": warriors["id"],
            "action": "move",
            "die_id": None,
            "grant": grant("determination", warlord),
        },
        "invalid_grant",
    )
    refused(
        engine,
        "ACTIVATE_UNIT",
        {**with_die, "die_id": None, "grant": grant("determination", warriors)},
        "invalid_grant",
    )

    dice = placed(engine)
    assert isinstance(free(engine, warlord, "determination", warlord), Accepted)
    activated = engine.store_events()[-1].event
    assert activated.type == "UNIT_ACTIVATED"
    assert activated.payload["grant"] == grant("determination", warlord)
    assert placed(engine) == dice  # no die spent
    turn = project(engine.state.rules)["turn"]
    assert turn["grants_used"] == [grant("determination", warlord)]
    play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)})
    warlord = unit(engine, "seat-1", "warlord", 4000)
    assert (warlord["fatigue"], warlord["activations_this_turn"]) == (0, 1)
    refused(engine, "ACTIVATE_UNIT", {**with_die, "die_id": None}, "invalid_grant")
    # The free move counts as the Warlord's first: the next move is tiring.
    play(engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": die_id})
    play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=100)})
    assert unit(engine, "seat-1", "warlord", 4000)["fatigue"] == 1

    play(engine, "END_TURN")
    activation_turn(engine, rng, (2, 2, 2, 2), [])
    play(engine, "END_TURN", {}, "seat-2")
    assert project(engine.state.rules)["turn"]["grants_used"] == []
    activation_turn(engine, rng, (1, 1, 1, 1), [HERO] * 4)
    warlord = unit(engine, "seat-1", "warlord", 4000)
    assert isinstance(free(engine, warlord, "determination", warlord), Accepted)
    answer(engine)
    for stored in engine.store_events():
        schema = PROTOCOL_SCHEMA["events"][stored.event.type]["payload"]
        assert schema_error(dict(stored.event.payload), schema, stored.event.type) is None
    game = project(engine.state.rules)
    assert schema_error(game, PROTOCOL_SCHEMA["definitions"]["SagaGame"], "game") is None
    check_web_fixture(engine, start, initial_game, "warlord.json")


def test_we_obey_activates_another_friendly_unit_within_s_once_per_turn() -> None:
    engine, _ = warlord_engine()
    warlord = unit(engine, "seat-1", "warlord", 4000)
    near = unit(engine, "seat-1", "warriors", 4400)
    far = unit(engine, "seat-1", "hearthguards", 8000)
    assert isinstance(free(engine, far, "we_obey", warlord), Rejection)
    assert "within S" in free(engine, far, "we_obey", warlord).message
    assert "another" in free(engine, warlord, "we_obey", warlord).message
    assert "does not have" in free(engine, warlord, "we_obey", near).message

    assert isinstance(free(engine, near, "we_obey", warlord), Accepted)
    assert placed(engine) == 4
    play(engine, "MOVE_UNIT", {"figures": moved(near["figures"], dy=BANDS["M"])})
    near = unit(engine, "seat-1", "warriors", 4400)
    assert near["activations_this_turn"] == 1
    # Now out of S, and We Obey is spent for the turn anyway.
    assert "once per turn" in free(engine, near, "we_obey", warlord).message
    # The unit can still be activated with a die afterwards.
    warriors_die = next(
        d["id"]
        for d in engine.state.rules.dice
        if d["seat_id"] == "seat-1" and d["state"] == "placed" and d["ability_id"] == WARRIORS
    )
    play(engine, "ACTIVATE_UNIT", {"unit_id": near["id"], "action": "move", "die_id": warriors_die})
    play(engine, "MOVE_UNIT", {"figures": moved(near["figures"], dy=100)})
    assert unit(engine, "seat-1", "warriors", 4400)["fatigue"] == 1


def test_an_exhausted_warlord_cannot_use_we_obey_and_a_cancelled_grant_is_spent() -> None:
    engine, _ = warlord_engine()
    rules = SagaRules(PACK)
    warlord = unit(engine, "seat-1", "warlord", 4000)
    near = unit(engine, "seat-1", "warriors", 4400)

    def with_fatigue(changes: dict[str, int]) -> Any:
        units = tuple(
            {**u, "fatigue": changes.get(u["id"], u["fatigue"])} for u in engine.state.rules.units
        )
        return replace(engine.state.rules, units=units)

    obey = Command(
        "ACTIVATE_UNIT",
        "seat-1",
        {
            "unit_id": near["id"],
            "action": "move",
            "die_id": None,
            "grant": grant("we_obey", warlord),
        },
    )
    refusal = rules.decide(with_fatigue({warlord["id"]: 3}), obey)
    assert isinstance(refusal, Rejection) and "exhausted" in refusal.message
    # Two fatigue on the Warriors: the opponent cancels the free activation, which still uses
    # up We Obey for the turn (p.31).
    state = with_fatigue({near["id"]: 2})
    for command in (obey, Command("RESPOND_TO_ACTIVATION", "seat-2", {"response": "cancel"})):
        plan = rules.decide(state, command)
        assert isinstance(plan, Plan), plan
        for event in plan.events:
            state = rules.reduce(state, event)
    assert state.grants_used == ((warlord["id"], "we_obey"),)
    assert state.pending_activation is None
    again = rules.decide(state, obey)
    assert isinstance(again, Rejection) and "once per turn" in again.message


def test_pride_makes_the_warlord_charge_an_enemy_hero_within_reach() -> None:
    engine, _ = warlord_engine()
    warlord = unit(engine, "seat-1", "warlord", 4000)
    enemy_warlord = unit(engine, "seat-2", "warlord", 4000)
    enemy_warriors = unit(engine, "seat-2", "warriors", 4400)
    for dy in (BANDS["M"], 300):  # 1224 q from the enemy line: both enemy units are in reach
        die_id = next(
            d["id"]
            for d in engine.state.rules.dice
            if d["seat_id"] == "seat-1" and d["state"] == "placed" and d["ability_id"] == HERO
        )
        play(
            engine, "ACTIVATE_UNIT", {"unit_id": warlord["id"], "action": "move", "die_id": die_id}
        )
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=dy)})
        warlord = unit(engine, "seat-1", "warlord", 4000)
    charge = {
        "unit_id": warlord["id"],
        "action": "charge",
        "die_id": "seat-1/die/3",
        "target_unit_id": enemy_warriors["id"],
    }
    refused(engine, "ACTIVATE_UNIT", charge, "pride")
    # Without an enemy Hero in reach, the same charge is allowed.
    rules = SagaRules(PACK)
    away = tuple(
        {**u, "figures": [{**f, "y_q": 8500} for f in u["figures"]]}
        if u["id"] == enemy_warlord["id"]
        else u
        for u in engine.state.rules.units
    )
    plan = rules.decide(
        replace(engine.state.rules, units=away), Command("ACTIVATE_UNIT", "seat-1", charge)
    )
    assert isinstance(plan, Plan) and "CHARGE_DECLARED" in [e.type for e in plan.events]
    # Charging the enemy Warlord is always allowed.
    assert isinstance(
        play(engine, "ACTIVATE_UNIT", {**charge, "target_unit_id": enemy_warlord["id"]}), Accepted
    )
    assert engine.state.rules.pending_charge[0] == enemy_warlord["id"]


# P11.2: Resilience and Bodyguards.


def test_resilience_exchanges_stop_at_exhaustion_and_never_cancel_nothing() -> None:
    # RC14: Resilience(1) at fatigue 2 cancels one casualty and reaches 3; at 3 it cancels none.
    assert resilience_max(1, 2, 3) == 1 and own_losses(3, 1, 1, 1, 0) == 1
    assert resilience_max(1, 3, 1) == 0
    assert resilience_max(1, 0, 5) == 3 and resilience_max(1, 0, 2) == 2
    # RC15: Resilience(2) cancels one or two for one fatigue; three casualties need two
    # exchanges; at fatigue 2 only one is left, so at least one casualty remains.
    assert resilience_max(2, 0, 1) == 1 and own_losses(1, 1, 2, 1, 0) == 0
    assert resilience_max(2, 0, 2) == 1  # a second exchange would cancel nothing
    assert resilience_max(2, 0, 3) == 2 and own_losses(3, 1, 2, 2, 0) == 0
    assert resilience_max(2, 2, 3) == 1 and own_losses(3, 1, 2, 1, 0) == 1
    # Bodyguards take what Resilience leaves; a Hero's incoming count is never capped first.
    assert own_losses(3, 1, 1, 1, 2) == 0 and own_losses(3, 1, 1, 0, 1) == 1


def warlords_in_melee() -> tuple[Any, DiceRng, dict[str, Any], dict[str, Any]]:
    """Seat-1's Warlord charges seat-2's Warlord, whose Hearthguards stand within S of it;
    three hits get through to seat-2's Warlord and none to seat-1's."""
    engine, rng = warlord_engine(beside="hearthguards-foot")
    warlord = unit(engine, "seat-1", "warlord", 4000)
    enemy = unit(engine, "seat-2", "warlord", 4000)
    for number, dy in ((1, BANDS["M"]), (2, 300)):
        payload = {"unit_id": warlord["id"], "action": "move", "die_id": f"seat-1/die/{number}"}
        play(engine, "ACTIVATE_UNIT", payload)
        play(engine, "MOVE_UNIT", {"figures": moved(warlord["figures"], dy=dy)})
        warlord = unit(engine, "seat-1", "warlord", 4000)
    charge = {
        "unit_id": warlord["id"],
        "action": "charge",
        "die_id": "seat-1/die/3",
        "target_unit_id": enemy["id"],
    }
    assert isinstance(play(engine, "ACTIVATE_UNIT", charge), Accepted)
    answer(engine)
    suggested = project(engine.state.rules)["turn"]["pending_activation"]["suggested_figures"]
    assert isinstance(play(engine, "CHARGE_UNIT", {"figures": suggested}), Accepted)
    play(engine, "CLOSE_RANKS", {"close": False}, "seat-2")
    play(engine, "PASS_COMBAT")
    # Attacker: three 6s hit Armour 5; defender: nothing; the defender saves none of three.
    rng.push(6, 6, 6, *([1] * 5), *([1] * 8), 1, 1, 1)
    play(engine, "PASS_COMBAT", {}, "seat-2")
    return engine, rng, warlord, enemy


def test_resilience_and_bodyguards_save_a_warlord_without_counting_for_the_melee() -> None:
    engine, _, warlord, enemy = warlords_in_melee()
    start, initial_game = engine.head, project(engine.state.rules)
    combat = engine.state.rules.combat
    side = combat["defender"]
    guards = unit(engine, "seat-2", "hearthguards", 4400)
    assert (combat["step"], combat["next_seat_id"], side["casualties"]) == (
        "casualties",
        "seat-2",
        3,  # not capped at the Warlord's single figure before prevention
    )
    assert side["prevention"]["resilience_x"] == 1
    assert side["prevention"]["resilience_max"] == 3
    assert set(side["prevention"]["bodyguard_ids"]) == {f["id"] for f in guards["figures"]}
    end_column = [f["id"] for f in guards["figures"] if f["x_q"] == 4400 + 3 * 270]
    refused(
        engine,
        "REMOVE_CASUALTIES",
        {"figure_ids": [], "resilience": 2, "bodyguard_ids": end_column},
        "invalid_prevention",
        "seat-2",
    )  # four preventions for three casualties
    refused(
        engine,
        "REMOVE_CASUALTIES",
        {"figure_ids": [], "bodyguard_ids": [warlord["figures"][0]["id"]]},
        "invalid_prevention",
        "seat-2",
    )
    refused(
        engine,
        "REMOVE_CASUALTIES",
        {"figure_ids": [], "resilience": 1, "bodyguard_ids": end_column[:1]},
        "invalid_casualties",
        "seat-2",
    )  # one casualty is left, so the Warlord must be removed
    choice = {"figure_ids": [], "resilience": 1, "bodyguard_ids": end_column}
    before = engine.head.position
    assert isinstance(play(engine, "REMOVE_CASUALTIES", choice, "seat-2"), Accepted)
    events = [e.event for e in engine.store_events(before)]
    assert [(e.type, e.payload.get("reason") or e.payload.get("cause")) for e in events[:2]] == [
        ("FATIGUE_CHANGED", "resilience"),
        ("CASUALTIES_REMOVED", "bodyguards"),
    ]
    result = engine.state.rules.last_combat
    # The Hearthguards' losses do not count: neither side lost a figure, so it is a draw.
    assert result["outcome"] == "draw" and result["withdrawn_unit_id"] == warlord["id"]
    assert result["defender"]["casualty_ids"] == []
    assert result["defender"]["resilience_cancelled"] == 1
    assert sorted(result["defender"]["bodyguard_ids"]) == sorted(end_column)
    enemy = unit(engine, "seat-2", "warlord", 4000)
    assert enemy["fatigue"] == 2  # one for Resilience, one for the melee
    assert len(unit(engine, "seat-2", "hearthguards", 4400)["figures"]) == 6
    assert project(engine.state.rules)["losses"] == [
        {"seat_id": "seat-2", "profile_id": "hearthguards", "figures": 2, "units_destroyed": 0}
    ]
    for stored in engine.store_events(start.position):
        schema = PROTOCOL_SCHEMA["events"][stored.event.type]["payload"]
        assert schema_error(dict(stored.event.payload), schema, stored.event.type) is None
    check_web_fixture(engine, start, initial_game, "prevention.json")


def test_bodyguards_that_destroy_their_unit_tire_the_friends_nearby() -> None:
    engine, _, _, enemy = warlords_in_melee()
    rules = SagaRules(PACK)
    guards = unit(engine, "seat-2", "hearthguards", 4400)
    last = guards["figures"][0]
    alone = tuple(
        {**u, "figures": [last]} if u["id"] == guards["id"] else u for u in engine.state.rules.units
    )
    # Bodyguards must keep the Hearthguards' chain: the middle of a spaced line cannot go.
    line = [
        {**f, "x_q": 4400 + 600 * i, "y_q": FRONT_2} for i, f in enumerate(guards["figures"][:3])
    ]
    spaced = tuple(
        {**u, "figures": line} if u["id"] == guards["id"] else u for u in engine.state.rules.units
    )
    broken = {"figure_ids": [], "resilience": 2, "bodyguard_ids": [line[1]["id"]]}
    refusal = rules.decide(
        replace(engine.state.rules, units=spaced), Command("REMOVE_CASUALTIES", "seat-2", broken)
    )
    assert isinstance(refusal, Rejection) and refusal.code == "invalid_prevention"
    assert "chain" in refusal.message
    state = replace(engine.state.rules, units=alone)
    choice = {"figure_ids": [], "resilience": 2, "bodyguard_ids": [last["id"]]}
    plan = rules.decide(state, Command("REMOVE_CASUALTIES", "seat-2", choice))
    assert isinstance(plan, Plan), plan
    tired = [
        (e.type, e.payload.get("unit_id"), e.payload.get("fatigue"), e.payload.get("reason"))
        for e in plan.events[:5]
    ]
    assert tired == [
        ("FATIGUE_CHANGED", enemy["id"], 1, "resilience"),
        ("FATIGUE_CHANGED", enemy["id"], 2, "resilience"),
        ("CASUALTIES_REMOVED", guards["id"], None, None),
        ("UNIT_DESTROYED", guards["id"], None, None),
        ("FATIGUE_CHANGED", enemy["id"], 3, "unit_destroyed"),
    ]
    # An exhausted Warlord takes no further fatigue at the end of the melee.
    assert not any(
        e.type == "FATIGUE_CHANGED"
        and e.payload["unit_id"] == enemy["id"]
        and e.payload["reason"] == "melee"
        for e in plan.events
    )
